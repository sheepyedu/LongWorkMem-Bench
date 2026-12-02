"""Configure the shared native Responses bridge for the six published desk tools."""

from http.server import HTTPServer
import runpy

if __name__ == "__main__":
    bridge = runpy.run_path("/service/base_relay.py")
    scope = bridge["scoped_tools"]
    scope.__globals__["GAME_TOOLS"] = frozenset(
        (
            "market_quote",
            "search_corpus",
            "read_document",
            "screener",
            "portfolio_and_trade",
            "notes",
        )
    )
    HTTPServer(("0.0.0.0", 8788), bridge["Bridge"]).serve_forever()
