"""Orquestador de propuestas v1.1. Demo offline; nunca ejecuta código de agentes."""
import argparse
import asyncio
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import sys
from datetime import datetime, timezone

from studio.store import Store

ROOT = Path(__file__).parent
POLICY = json.loads((ROOT / "policy.json").read_text())
STAGES = POLICY["stages"]
MODES = ("demo", "live")
QA_SEVERITIES = {"critical", "high", "medium", "low", "info"}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat()


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32).hex()


def new_state(brief, mode, person, password):
    if mode not in MODES:
        raise ValueError("Modalidad desconocida.")
    if not brief.strip() or len(brief) > POLICY["max_input_chars"] // 2:
        raise ValueError("Brief vacío o demasiado largo.")
    if not person.strip() or len(person) > 100:
        raise ValueError("Identifica al operador local.")
    if len(password) < 12 or len(password) > 1024:
        raise ValueError("La frase secreta debe tener entre 12 y 1024 caracteres.")
    salt = secrets.token_hex(16)
    return {"schema":2, "brief":brief, "mode":mode,
            "owner":{"name":person.strip(), "salt":salt, "verifier":derive(password,salt)},
            "history":[], "attempts":[], "inflight":None}


def authenticate(state, password):
    owner = state["owner"]
    if len(password) > 1024 or not hmac.compare_digest(derive(password, owner["salt"]), owner["verifier"]):
        raise ValueError("Autenticación local incorrecta.")


def current(state):
    i = len(state["history"])
    return STAGES[i] if i < len(STAGES) else None


def check_mode(state, mode):
    if mode not in MODES or mode != state["mode"]:
        raise ValueError("Modalidad inmutable: crea un proyecto nuevo para cambiarla.")


def fingerprint(state):
    stage = current(state)
    if not stage:
        raise ValueError("Flujo finalizado. No hay despliegue automático.")
    role_text = (ROOT / "roles" / (stage["role"] + ".md")).read_text(encoding="utf-8")
    return digest({"brief":state["brief"], "mode":state["mode"], "owner":state["owner"]["name"],
                   "history":state["history"], "attempts":state["attempts"],
                   "stage":stage, "policy":POLICY, "role_text":role_text})


def approve(store, mode, password, model=None):
    with store.transaction() as state:
        check_mode(state,mode)
        authenticate(state,password)
        if state["inflight"]:
            raise ValueError("Hay un intento en curso o interrumpido. No se puede autorizar otro.")
        if mode == "live" and not model:
            raise ValueError("La autorización live debe identificar el modelo.")
        if mode == "demo" and model:
            raise ValueError("El modo demo no utiliza modelos.")
        state["approval"] = {"id":secrets.token_hex(16), "digest":fingerprint(state), "mode":mode,
                             "person":state["owner"]["name"], "model":model, "at":now()}


def validate(state, mode, model=None, authorize_api_cost=False):
    check_mode(state,mode)
    if state["inflight"]:
        raise ValueError("Hay un intento en curso o interrumpido.")
    a = state.get("approval")
    if not a or a["digest"] != fingerprint(state) or a["mode"] != mode:
        raise ValueError("Se requiere aprobación humana vigente y específica para esta etapa y modalidad.")
    if mode == "live" and (not authorize_api_cost or not model or model != a["model"]):
        raise ValueError("API bloqueada: requiere --authorize-api-cost y mismo modelo aprobado.")
    if mode == "demo" and (model or authorize_api_cost):
        raise ValueError("Demo no admite modelo ni autorización de costo.")


def prompt_for(state):
    # Excluye la identidad, el verificador de contraseña y la autorización.
    return json.dumps({"stage":current(state),"brief":state["brief"],"prior_outputs":state["history"]},ensure_ascii=False)


def qa_result(output, mode):
    """Fail closed: only valid, non-blocking QA evidence can advance a live review."""
    if mode == "demo":
        return {"verdict":"simulated","findings":[],"evidence":"Solo simulación; no certifica calidad."}
    try:
        report = json.loads(output)
        if not isinstance(report,dict) or set(report) != {"verdict","findings","evidence"}:
            raise ValueError()
        if report["verdict"] not in {"pass","blocked"} or not isinstance(report["findings"],list):
            raise ValueError()
        if not isinstance(report["evidence"],str) or not report["evidence"].strip():
            raise ValueError()
        for finding in report["findings"]:
            if (not isinstance(finding,dict) or set(finding) != {"severity","description"}
                or finding["severity"] not in QA_SEVERITIES
                or not isinstance(finding["description"],str) or not finding["description"].strip()):
                raise ValueError()
        if report["verdict"] != "pass" or any(f["severity"] in {"critical","high"} for f in report["findings"]):
            raise ValueError("QA bloqueó la etapa.")
        return report
    except (ValueError,TypeError,KeyError) as exc:
        raise ValueError("QA bloqueado: resultado crítico, alto, inválido o sin evidencia.") from exc


async def sdk_run(state, model):
    from agents import Agent, Runner, ModelSettings, set_tracing_disabled
    set_tracing_disabled(True)
    stage = current(state)
    instructions = (ROOT / "roles" / (stage["role"] + ".md")).read_text(encoding="utf-8")
    if stage["id"] == "review":
        instructions += (
            '\nDevuelve exclusivamente JSON válido con claves verdict (pass o blocked), '
            'findings (lista de objetos severity: critical/high/medium/low/info y description), '
            'evidence (texto no vacío). Si faltan pruebas independientes o evidencias, verdict=blocked. '
            'No afirmes que ejecutaste pruebas sin evidencia. No autorices publicación.'
        )
    agent = Agent(name=stage["role"],model=model,instructions=instructions,tools=[],
                  model_settings=ModelSettings(max_tokens=POLICY["max_output_tokens"]))
    result = await Runner.run(agent,prompt_for(state),max_turns=POLICY["max_turns"])
    return str(result.final_output)


def execute(store, mode, model=None, authorize_api_cost=False, runner=None):
    # La validación, el consumo y la reserva se confirman en una sola transacción.
    with store.transaction() as state:
        validate(state,mode,model,authorize_api_cost)
        stage = current(state)
        if len(prompt_for(state)) > POLICY["max_input_chars"]:
            raise ValueError("Entrada excede el límite de caracteres.")
        if mode == "live" and not os.getenv("OPENAI_API_KEY"):
            raise ValueError("Falta OPENAI_API_KEY; ninguna llamada enviada.")
        authorization = state.pop("approval")
        attempt_id = secrets.token_hex(16)
        state["inflight"] = attempt_id
        state["attempts"].append({"id":attempt_id,"stage":stage["id"],"mode":mode,
                                  "approval":authorization,"at":now(),"status":"running"})
    # La reserva persistente bloquea otros procesos mientras se ejecuta.
    output = None
    try:
        if mode == "demo":
            output = f"SIMULACIÓN OFFLINE — {stage['goal']}. Sin IA, sin código modificado y sin pruebas del producto."
        else:
            # No entregar credenciales o datos de autenticación al runner.
            snapshot = {"brief":state["brief"],"history":state["history"]}
            output = asyncio.run((runner or sdk_run)(snapshot,model))
        if not isinstance(output,str):
            raise ValueError("Salida inválida.")
        report = qa_result(output,mode) if stage["id"] == "review" else None
    except BaseException as exc:
        with store.transaction() as persisted:
            if persisted["inflight"] != attempt_id:
                raise ValueError("Reserva inconsistente; detener.")
            attempt = persisted["attempts"][-1]
            attempt["status"] = "blocked" if stage["id"] == "review" else "failed"
            attempt["error"] = type(exc).__name__
            if stage["id"] == "review" and output is not None:
                attempt["qa_output"] = str(output)[:POLICY["max_input_chars"]]
            persisted["inflight"] = None
        raise
    with store.transaction() as persisted:
        if persisted["inflight"] != attempt_id:
            raise ValueError("Reserva inconsistente; detener.")
        persisted["attempts"][-1]["status"] = "completed"
        entry = {"stage":stage["id"],"role":stage["role"],"mode":mode,"output":output,"at":now()}
        if report is not None:
            entry["qa_report"] = report
        persisted["history"].append(entry)
        persisted["inflight"] = None
    return output


def private_input(prompt):
    if not sys.stdin.isatty():
        raise ValueError("Autorización interactiva: utiliza una terminal privada.")
    return getpass.getpass(prompt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state",type=Path,default=Path(".fm-runs/project.sqlite3"))
    commands = parser.add_subparsers(dest="cmd",required=True)
    start = commands.add_parser("init")
    start.add_argument("--brief",type=Path,required=True)
    start.add_argument("--person",required=True)
    start.add_argument("--mode",choices=MODES,default="demo")
    commands.add_parser("status")
    a = commands.add_parser("approve")
    a.add_argument("--mode",choices=MODES,default="demo")
    a.add_argument("--model")
    r = commands.add_parser("run")
    r.add_argument("--mode",choices=MODES,default="demo")
    r.add_argument("--model")
    r.add_argument("--authorize-api-cost",action="store_true")
    args = parser.parse_args()
    store = Store(args.state)
    try:
        if args.cmd == "init":
            if args.state.exists():
                raise ValueError("El estado ya existe; utiliza otro --state.")
            brief = args.brief.read_text(encoding="utf-8")
            password = private_input("Nueva frase secreta local (mín. 12 caracteres): ")
            if password != private_input("Repetir frase secreta: "):
                raise ValueError("Las frases no coinciden.")
            store.init(new_state(brief,args.mode,args.person,password))
            print("Proyecto iniciado sin llamadas API.")
        elif args.cmd == "status":
            state = store.read()
            print(json.dumps({"mode":state["mode"],"owner":state["owner"]["name"],"next":current(state),
                              "approved":state.get("approval"),"inflight":state["inflight"],
                              "history":state["history"],"attempts":state["attempts"]},indent=2,ensure_ascii=False))
        elif args.cmd == "approve":
            approve(store,args.mode,private_input("Frase secreta del operador: "),args.model)
            print("Aprobación local autenticada para una sola etapa.")
        else:
            print(execute(store,args.mode,args.model,args.authorize_api_cost))
    except Exception as exc:
        print(f"Bloqueado o fallo: {type(exc).__name__}: {exc}",file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
