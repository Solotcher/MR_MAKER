"""pytest 공통 설정.

pyproject의 ``--basetemp=.tmp/pytest``는 부모 ``.tmp``가 없으면 실패한다.
저장소를 막 클론한 상태에서도 테스트가 돌도록 부모 디렉터리를 보장한다.
"""
from pathlib import Path

Path(__file__).resolve().parent.joinpath(".tmp").mkdir(exist_ok=True)
