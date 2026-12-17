import io, sys, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, 'violac/src')
from utils.logger import LOGGER_CONTROLLER
from frontend.global_parser import GlobalParser
import frontend.global_parser as gp

# 拦截_raise_unexpected_token：打印调用点
original = GlobalParser._raise_unexpected_token
def traced(self, *args, **kwargs):
    import traceback
    tb = traceback.extract_stack()
    frames = [f"{os.path.basename(f.filename)}:{f.lineno}:{f.name}" for f in tb[-6:]]
    with open("violac/scratch_test/a284_extuse/dbg.txt", "a", encoding="utf-8") as d:
        d.write("RAISE: " + " <- ".join(frames) + chr(10))
    return original(self, *args, **kwargs)
GlobalParser._raise_unexpected_token = traced

ws = os.path.abspath('violac/scratch_test/a284_extuse')
LOGGER_CONTROLLER.config_workspace(ws, os.path.join(ws, 'out'))
LOGGER_CONTROLLER.open()
parser = GlobalParser(ws)
try:
    parser.parse_to_file(os.path.abspath('violac/scratch_test/a284_extuse/main.vla'))
finally:
    LOGGER_CONTROLLER.close()
