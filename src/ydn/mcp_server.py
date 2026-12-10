"""MCP server: Degree Navigator's tools for Claude and other AI assistants.

Run locally (no account, no hosting), from the repo:
  pip install -r requirements.txt "mcp>=2.3,<3"
  claude mcp add degree-navigator -e PYTHONPATH=$PWD/src -- python3 -m ydn.mcp_server
"""
import functools

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import mcp_tools as t

server = MCPServer(
    "degree-navigator",
    instructions=("Unofficial York University degree checker built on York's public Academic Calendar. "
                  "Ask which calendar year the student started in; find the program with search_programs; "
                  "then audit_degree_public with the student's courses. Use check_plan for a term-by-term plan, "
                  "compare_programs for a what-if, get_course for prerequisites. Cite citation_url, say the result is "
                  "unofficial, and never present it as graduation eligibility."))


def _plain_errors(fn):
    """A bad program id or year reaches the assistant as a readable message, not a generic failure."""
    @functools.wraps(fn)
    def run(*a, **kw):
        try:
            return fn(*a, **kw)
        except ValueError as e:
            raise ToolError(str(e)) from e
    return run


for fn in (t.list_years, t.search_programs, t.get_program, t.audit_degree_public, t.does_course_count,
           t.get_course, t.check_plan, t.compare_programs):
    server.add_tool(_plain_errors(fn), structured_output=True)


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
