import sys

if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--_watchdog":
        from fluid_cursor.win32_safety import run_watchdog_loop

        run_watchdog_loop(int(sys.argv[2]))
        sys.exit(0)

    from fluid_cursor.main import main

    main()
