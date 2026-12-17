import io, sys, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, 'violac/src')
from utils.logger import LOGGER_CONTROLLER
from frontend.global_parser import GlobalParser
ws = os.path.abspath('violac/scratch_test/a284_extuse')
LOGGER_CONTROLLER.config_workspace(ws, os.path.join(ws, 'out'))
LOGGER_CONTROLLER.open()
parser = GlobalParser(ws)
try:
    result = parser.parse_to_file(os.path.abspath('violac/scratch_test/a284_extuse/main.vla'))
    print('state:', result.state)
    if result is None or result.state.name == 'DELAYED':
        print('tasks:', parser._tasks)
    for ex in parser._exceptions:
        print('EXC:', str(ex).replace(chr(10), ' | ')[:300])
finally:
    LOGGER_CONTROLLER.close()
