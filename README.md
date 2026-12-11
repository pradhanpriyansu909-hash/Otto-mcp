# All-in-One Assistant MCP

A starter MCP server built with FastMCP. It includes:

- Calculator (safe arithmetic parser, not Python `eval`)
- Public web search (DuckDuckGo HTML results)
- Workspace file listing, reading, writing, and text search
- UTC date/time
- Length, mass, and temperature conversions
- JSON validation
- Word/character/line counting
- An information resource and two reusable prompts

## Important safety limits

- File tools are restricted to the `workspace/` folder.
- Text file reads and writes are limited to 1 MB.
- `write_file` will not overwrite an existing file unless `overwrite=true`.
- This starter does not include authentication. Do not expose it publicly as-is, especially because it has file-writing tools. Add authentication and review access controls before a public deployment.
- Web search depends on DuckDuckGo's public HTML interface and may stop working if that site changes.

## Run locally

Python 3.10 or newer is recommended.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
python server.py
```

The local MCP endpoint is:

`http://localhost:8000/mcp`

The workspace folder is created automatically.

## Deploy to get a public URL

1. Create a GitHub repository and upload these project files.
2. Deploy the repository on a Python hosting service that supports web services (for example Render, Railway, or a VPS).
3. Set the start command to `python server.py`.
4. Set the service port to the platform's `PORT` environment variable if required.
5. Add authentication before enabling public access.
6. Once deployment succeeds, the MCP URL will be:

`https://YOUR-HOSTNAME/mcp`

Replace `YOUR-HOSTNAME` with the real hostname supplied by your hosting provider. This placeholder is not a live URL.

## Connect a client

Use the deployed URL ending in `/mcp` in an MCP client that supports Streamable HTTP. For local testing, use `http://localhost:8000/mcp`.

## Included MCP components

Tools are registered with `@mcp.tool`, the information endpoint is registered with `@mcp.resource`, and prompt templates use `@mcp.prompt`.
