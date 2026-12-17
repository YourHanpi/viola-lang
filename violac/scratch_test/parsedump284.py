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
    parser.parse_to_file(os.path.abspath('violac/scratch_test/a284_extuse/main.vla'))
    print('imports keys:', sorted(parser._imports.keys()))
    for k, v in sorted(parser._imports.items()):
        if 'Cat' in k or 'cat' in k:
            print('  import:', k, '->', v)
    print('symbol_types Cat:', parser._symbol_types.get('Cat'))
    print('loaded entries:')
    for e in sorted(parser._loaded_entries):
        if 'describe' in e or 'legsPlus' in e or 'ext' in e:
            print('  E:', e.replace(chr(10), ' | ')[:160])
finally:
    LOGGER_CONTROLLER.close()
