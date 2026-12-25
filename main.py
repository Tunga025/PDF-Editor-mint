import sys
import traceback


def report(error):
    """The window may not exist yet, so write the problem down and let the system show it."""
    from pdfthai.system import SYSTEM
    text = "".join(traceback.format_exception(error))
    try:
        SYSTEM.log_folder().mkdir(parents=True, exist_ok=True)
        with open(SYSTEM.log_folder() / "error.log", "a", encoding="utf-8") as log:
            log.write(text + "\n")
    except OSError:
        pass
    if not SYSTEM.show_start_error(text[-900:]):
        raise error


try:
    if sys.argv[1:2] == ["--read-letters"]:  # a second process of a window that is open already
        from pdfthai.letters import main
        code = main(sys.argv[2:])
    else:
        from pdfthai.app import main
        code = main()
except Exception as problem:
    if sys.argv[1:2] == ["--read-letters"]:
        print(repr(problem), file=sys.stderr)
    else:
        report(problem)
    code = 1
sys.exit(code)
