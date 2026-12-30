"""Approval page: python -m agentguard.web --approvals approvals.db  (this computer only)."""

import argparse
import html
import secrets

from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .approvals import Store

STYLE = "body{font-family:sans-serif;max-width:720px;margin:2em auto}code{word-break:break-all}form{display:inline}"


def create_app(store: Store) -> FastAPI:
    app = FastAPI()
    # Another website open in your browser must not be able to approve calls:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    token = secrets.token_urlsafe()

    @app.middleware("http")
    async def no_framing(request, call_next):
        # Another website could otherwise lay this page under its own and steal a click on Approve.
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        return response

    def describe(tool: str, arguments: str) -> str:
        # tool and arguments come from the agent, so they are escaped
        return f"<b>{html.escape(tool)}</b> <code>{html.escape(arguments)}</code>"

    def button(row: int, verdict: str, label: str) -> str:
        return (
            f'<form method="post" action="/decide"><input type="hidden" name="token" value="{token}">'
            f'<input type="hidden" name="row" value="{row}">'
            f'<button name="verdict" value="{verdict}">{label}</button></form>'
        )

    @app.get("/", response_class=HTMLResponse)
    def page() -> str:
        waiting = "".join(
            f"<li>{describe(tool, args)} {button(row, 'approved', 'Approve')} {button(row, 'denied', 'Deny')}</li>"
            for row, tool, args in store.pending()
        )
        done = "".join(f"<li>{describe(tool, args)}: {status}</li>" for tool, args, status in store.history())
        return (
            f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="2">'
            f"<title>AgentGuard</title><style>{STYLE}</style>"
            f"<h1>Waiting for you</h1><ul>{waiting or '<li>Nothing</li>'}</ul><h2>History</h2><ul>{done}</ul>"
        )

    @app.post("/decide")
    def decide(row: int = Form(), verdict: str = Form(), token_sent: str = Form(alias="token")):
        if not secrets.compare_digest(token_sent.encode(), token.encode()):
            raise HTTPException(403, "bad token")
        if verdict not in {"approved", "denied"}:
            raise HTTPException(400, "bad verdict")
        store.resolve(row, verdict)
        return RedirectResponse("/", status_code=303)

    return app


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--approvals", default="approvals.db")
    parser.add_argument("--port", type=int, default=8790)
    args = parser.parse_args()
    uvicorn.run(create_app(Store(args.approvals)), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
