"""애플리케이션 진입점: python -m studiostem.app / Studiostem.exe [--smoke INPUT OUTDIR]"""
from __future__ import annotations

import sys


def _smoke(inp: str, outdir: str, mode: str = "2stem") -> int:
    """패키지 스모크: 5초 WAV → CPU 분리 → 전사(MIDI/MusicXML) → 판정."""
    from pathlib import Path

    from studiostem.pipeline.job import Job, JobStatus
    from studiostem.pipeline.queue import process_job, process_transcribe_job
    from studiostem.separation.engine import Device

    job = Job(source=Path(inp), mode=mode, exclude={"vocals"},
              output_dir=Path(outdir), formats=("wav",),
              transcribe_formats=("midi", "musicxml"))
    process_job(job, Device("cpu", -1, "CPU"), cancel=lambda: False)
    if job.status == JobStatus.DONE:
        process_transcribe_job(job, cancel=lambda: False)
    combined = [p for p in job.outputs if p.name.endswith("_MIDI.mid")]
    if combined:
        from studiostem.transcribe.midi_out import load_combined
        info = load_combined(combined[0])
        print(f"smoke: bpm={info['bpm']:.1f} type1={info['type1']} "
              f"tracks={sorted(info['tracks'])}")
    print(f"smoke: {job.status.value} {job.error or ''}")
    for p in job.outputs:
        print(f"  output: {p}")
    return 0 if job.status == JobStatus.DONE and combined else 1


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "--smoke":
        if len(args) < 3:
            print("usage: Studiostem --smoke INPUT OUTDIR [2stem|6stem]")
            return 2
        return _smoke(args[1], args[2], args[3] if len(args) > 3 else "2stem")

    from PySide6.QtWidgets import QApplication

    from studiostem.ui.main_window import MainWindow
    from studiostem.ui.theme import apply_theme
    app = QApplication(sys.argv)
    apply_theme(app)
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
