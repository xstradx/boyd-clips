"""Run task-owned checks with isolated imports and no credential loader."""
from pathlib import Path
import os,sys,tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/'src'))
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import pytest
if __name__=='__main__':
    # Windows sandbox's redirected system TEMP can create directories that
    # child writes/cleanup cannot access. Keep all test fixtures in this copy.
    temp_base=ROOT/'.source-test-temp';temp_base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='checks-',dir=temp_base) as task_temp:
        os.environ['TEMP']=os.environ['TMP']=task_temp
        tempfile.tempdir=task_temp
        raise SystemExit(pytest.main(sys.argv[1:] or ['-q','tests/test_source_selection.py','tests/test_source_selection_integration.py','tests/test_source_render_regressions.py','tests/test_source_house_handoff.py','tests/test_source_contract_regressions.py','tests/test_source_frame_geometry.py','tests/test_shared_budget.py','tests/test_caption_boundaries.py']))
