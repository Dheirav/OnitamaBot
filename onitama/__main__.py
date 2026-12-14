import sys

if sys.argv[1:2] == ["web"]:
    from .server import main

    raise SystemExit(main(sys.argv[2:]))

if sys.argv[1:2] == ["games"]:
    from .games import main

    raise SystemExit(main(sys.argv[2:]))

from .cli import main

raise SystemExit(main())
