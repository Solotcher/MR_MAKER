"""애플리케이션 진입점: python -m studiostem.app / Studiostem.exe [--smoke INPUT OUTDIR]"""
from __future__ import annotations

import sys


def _smoke(inp: str, outdir: str) -> int:
    """패키지 스모크: 5초 WAV를 CPU 2-Stem으로 분리하고 종료코드로 판정한다(Task 9)."""
    from pathlib import Path

    from studiostem.pipeline.job import Job, JobStatus
    from studiostem.pipeline.queue import process_job
    from studiostem.separation.engine import Device

    job = Job(source=Path(inp), mode="2stem", exclude={"vocals"},
              output_dir=Path(outdir), formats=("wav",))
    process_job(job, Device("cpu", -1, "CPU"), cancel=lambda: False)
    print(f"smoke: {job.status.value} {job.error or ''}")
    for p in job.outputs:
        print(f"  output: {p}")
    return 0 if job.status == JobStatus.DONE else 1


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--smoke":
        if len(args) < 3:
            print("usage: Studiostem --smoke INPUT OUTDIR")
            return 2
        return _smoke(args[1], args[2])

    from PySide6.QtWidgets import QApplication

    from studiostem.ui.main_window import MainWindow
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
