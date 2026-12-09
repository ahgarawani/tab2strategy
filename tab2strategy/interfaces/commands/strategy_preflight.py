"""Read deployed Strategy capabilities without persisting secrets or object changes."""

from tab2strategy.adapters.workers.strategy_preflight import (
    strategy_preflight,
    load_settings,
    relevant_flags,
    summarize,
    connection,
)


def main():
    return strategy_preflight()


if __name__ == "__main__":
    main()
