"""Orquestador de propuestas. Por defecto es offline; nunca ejecuta código de agentes."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).parent
POLICY = json.loads((ROOT / "policy.json").read_text())
STAGES = POLICY["stages"]

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def now():
    return datetime.now(timezone.utc).isoformat()

def save(path, state):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def current(state):
    i = len(state["history"])
    return STAGES[i] if i < len(STAGES) else None

def fingerprint(state):
    stage = current(state)
    if not stage:
        raise ValueError("Flujo finalizado. No hay despliegue automático.")
    role_text = (ROOT / "roles" / (stage["role"] + ".md")).read_text(encoding="utf-8")
    return digest({"brief":state["brief"], "history":state["history"], "stage":stage, "policy":POLICY, "role_text":role_text})

def approve(state, mode, person, model=None):
    if not person.strip():
        raise ValueError("Identifica a la persona responsable.")
    if mode == "live" and not model:
        raise ValueError("La autorización live debe identificar el modelo.")
    state["approval"] = {"digest":fingerprint(state), "mode": mode, "person": person, "model": model, "at":now()}

def validate(state, mode, model=None, authorize_api_cost=False):
    a = state.get("approval")
    if not a or a["digest"] != fingerprint(state) or a["mode"] != mode:
        raise ValueError("Se requiere aprobación humana vigente y específica para esta etapa y modalidad.")
    if mode == "live" and (not authorize_api_cost or not model or model != a["model"]):
        raise ValueError("API bloqueada: requiere --authorize-api-cost y mismo modelo aprobado.")

def prompt_for(state):
    return json.dumps({"stage":current(state),"brief":state["brief"],"prior_outputs":state["history"]},ensure_ascii=False)

async def sdk_run(state, model):
    # Importación tardía: el modo demo no requiere SDK ni API.
    from agents import Agent, Runner, ModelSettings, set_tracing_disabled
    set_tracing_disabled(True)
    stage = current(state)
    instructions = (ROOT / "roles" / (stage["role"] + ".md")).read_text(encoding="utf-8")
    agent = Agent(name=stage["role"], model=model, instructions=instructions,
                  tools=[], model_settings=ModelSettings(max_tokens=POLICY["max_output_tokens"]))
    result = await Runner.run(agent, prompt_for(state), max_turns=POLICY["max_turns"])
    return str(result.final_output)

def execute(path, state, mode, model=None, authorize_api_cost=False, runner=None):
    validate(state, mode, model, authorize_api_cost)
    stage = current(state)
    if len(prompt_for(state)) > POLICY["max_input_chars"]:
        raise ValueError("Entrada excede el límite de caracteres. Revisar el alcance.")
    if mode == "live" and not os.getenv("OPENAI_API_KEY"):
        raise ValueError("Falta OPENAI_API_KEY; ninguna llamada enviada.")
    # Consumir autorización ANTES del intento. Ante un fallo no reintentar automáticamente.
    authorization = state.pop("approval")
    state["attempts"].append({"stage":stage["id"],"mode":mode,"approval":authorization,"at":now()})
    save(path, state)
    if mode == "demo":
        output = f"SIMULACIÓN OFFLINE — {stage['goal']}. Sin IA, sin código modificado y sin pruebas del producto."
    else:
        output = asyncio.run((runner or sdk_run)(state, model))
    state["history"].append({"stage":stage["id"],"role":stage["role"],"mode":mode,"output":output,"at":now()})
    save(path,state)
    return output

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state",type=Path,default=Path(".fm-runs/project.json"))
    commands = parser.add_subparsers(dest="cmd", required=True)
    start = commands.add_parser("init")
    start.add_argument("--brief",type=Path,required=True)
    commands.add_parser("status")
    a = commands.add_parser("approve")
    a.add_argument("--person",required=True)
    a.add_argument("--mode",choices=["demo","live"],default="demo")
    a.add_argument("--model")
    r = commands.add_parser("run")
    r.add_argument("--mode",choices=["demo","live"],default="demo")
    r.add_argument("--model")
    r.add_argument("--authorize-api-cost",action="store_true")
    args = parser.parse_args()
    try:
        if args.cmd == "init":
            if args.state.exists():
                raise ValueError("El estado ya existe; utiliza otro --state.")
            brief = args.brief.read_text(encoding="utf-8")
            if not brief.strip() or len(brief)>POLICY["max_input_chars"]//2:
                raise ValueError("Brief vacío o demasiado largo.")
            args.state.parent.mkdir(parents=True,exist_ok=True)
            save(args.state,{"brief":brief,"history":[],"attempts":[]})
            print("Proyecto iniciado sin llamadas API.")
        else:
            state = load(args.state)
            if args.cmd == "status":
                print(json.dumps({"next":current(state),"approved":state.get("approval"),"history":state["history"],"attempts":state["attempts"]},indent=2,ensure_ascii=False))
            elif args.cmd == "approve":
                approve(state,args.mode,args.person,args.model); save(args.state,state)
                print("Aprobación local registrada para una sola etapa.")
            else:
                print(execute(args.state,state,args.mode,args.model,args.authorize_api_cost))
    except Exception as e:
        print(f"Bloqueado o fallo: {type(e).__name__}: {e}",file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
