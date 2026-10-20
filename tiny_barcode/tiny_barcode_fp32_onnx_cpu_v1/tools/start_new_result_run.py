from pathlib import Path
from common import DEFAULT_RESULTS_ROOT, start_new_result_run

if __name__ == '__main__':
    start_new_result_run(Path(DEFAULT_RESULTS_ROOT), 'latest')
