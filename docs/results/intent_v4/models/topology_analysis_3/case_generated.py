import json
from pathlib import Path
import numpy as np

def case_generated():
    case=json.loads(Path(__file__).with_name("case.json").read_text())
    for key in ("bus","gen","branch"): case[key]=np.array(case[key],dtype=float)
    return case
