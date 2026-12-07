import multiprocessing
import os
import sys


def selftest(out_dir):
    """Headless end-to-end check of every book type. Used by CI."""
    from bookforge import books
    settings = {"output_dir": out_dir, "author": "Test Author", "ollama_url": "http://127.0.0.1:9"}
    specs = [
        {"type": "coloring", "title": "Selftest Mandalas", "style": "mixed", "pages": 6, "seed": 1},
        {"type": "coloring", "title": "Selftest Quotes", "style": "quotes", "pages": 3, "seed": 2},
        {"type": "puzzle", "title": "Selftest Puzzles", "puzzle_type": "mixed", "count": 6, "seed": 3},
        {"type": "lowcontent", "title": "Selftest Journal", "template": "weekly_planner", "pages": 30, "seed": 4},
        {"type": "puzzle", "title": "Selftest Mazes", "puzzle_type": ["maze"], "count": 9, "difficulty": "easy",
         "maze_shape": "mixed", "maze_theme": "mixed", "seed": 6},
        {"type": "puzzle", "title": "Selftest Crosswords", "puzzle_type": ["crossword", "scramble"], "count": 4,
         "difficulty": "expert", "seed": 7},
        {"type": "coloring", "title": "Selftest Kids", "style": "kids_objects", "detail": 0.1, "pages": 3, "seed": 8},
        {"type": "activity", "title": "Selftest Activity", "pages": 40, "difficulty": "beginner", "seed": 12},
        {"type": "novel", "title": "Selftest Novel", "genre": "Mystery", "target_words": 2000, "chapters": 3,
         "_fake_llm": True, "seed": 5},
    ]
    for s in specs:
        out = books.run_job(s, settings)
        for rel in ("KDP/interior.pdf", "KDP/cover.pdf", "listing.txt", "front_cover.jpg"):
            p = os.path.join(out, rel)
            assert os.path.getsize(p) > 500, p
        from bookforge import preflight
        res = preflight.check(out, out_dir)
        fails = [r for r in res if r[0] == "fail" and r[1] != "Duplicates"]
        assert not fails, f"pre-flight failed for {out}: {fails}"
        print("OK", s["type"], out, preflight.summary(res)[1], flush=True)
    # series: next volume of the first coloring book
    first = os.path.join(out_dir, "Selftest Mandalas")
    nxt = books.next_in_series(first, 1)[0]
    assert nxt["title"].endswith("Vol. 2") and nxt["dna"], nxt.get("title")
    print("OK series", books.run_job(nxt, settings), flush=True)
    print("SELFTEST OK", flush=True)


def _fix_streams(log_path=None):
    if sys.stdout is None or sys.stderr is None:
        if log_path is None:
            d = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "BookForge")
            os.makedirs(d, exist_ok=True)
            log_path = os.path.join(d, "bookforge.log")
        f = open(log_path, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = f
        if sys.stderr is None:
            sys.stderr = f


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    marker = os.environ.get("BOOKFORGE_UPDATE_MARKER")
    if marker and len(sys.argv) == 1:
        with open(marker, "w") as f:
            f.write(os.path.abspath(sys.executable))
        sys.exit(0)
    if len(sys.argv) >= 3 and sys.argv[1] == "--test-update":
        _fix_streams(sys.argv[2] + ".log")
        from bookforge import updater
        updater.install_and_restart(sys.argv[2])
        os._exit(0)
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        _fix_streams(os.path.join(sys.argv[2], "selftest.log") if os.path.isdir(sys.argv[2]) else None)
        try:
            selftest(sys.argv[2])
        except Exception:
            import traceback
            os.makedirs(sys.argv[2], exist_ok=True)
            with open(os.path.join(sys.argv[2], "selftest.error.txt"), "w") as f:
                traceback.print_exc(file=f)
            traceback.print_exc()
            sys.exit(1)
        sys.exit(0)
    _fix_streams()
    from bookforge.gui import main
    main()
