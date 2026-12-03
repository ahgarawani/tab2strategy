"""Read local ignored .env without shell expansion; run read-only SDK discovery."""
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from service.adapters.strategy_sdk import probe


def main():
    env=ROOT/'.env'
    if env.exists():
        for line in env.read_text().splitlines():
            if line and not line.startswith('#') and '=' in line:
                key,value=line.split('=',1)
                os.environ.setdefault(key,value)
    try:
        result=probe()
    except ImportError:
        raise SystemExit('Install service/requirements-strategy.txt in the project .venv first')
    except ValueError as exc:
        raise SystemExit(str(exc))
    except Exception as exc:
        raise SystemExit(f'SDK discovery failed ({type(exc).__name__}); check local authentication and network settings. No object writes were requested.')
    out=ROOT/'outputs/strategy_discovery';out.mkdir(parents=True,exist_ok=True)
    (out/'sdk_probe.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
