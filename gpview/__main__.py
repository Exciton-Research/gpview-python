import sys

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "gui":
        from .desktop import main
        raise SystemExit(main(sys.argv[2:]))
    elif len(sys.argv) > 1 and sys.argv[1] == "analyze":
        from .analysis import main
        main(sys.argv[2:])
    else:
        from .cli import main
        main()
