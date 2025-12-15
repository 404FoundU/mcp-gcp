Cursor Prompt

Act as a Principal Python Architect. I need you to build a local **MCP (Model Context Protocol)** application that integrates with **Google Gemini**.

The system has two parts:
1.  `server.py`: An MCP Server that fetches Google Cloud Platform (GCP) logs and metrics.
2.  `client.py`: A CLI application that connects the MCP Server to the Gemini API.

### Technical Stack
* **MCP SDK:** `mcp` (standard library) and `mcp.server.fastmcp`.
* **LLM SDK:** `google-genai` (The *new* Google GenAI SDK, v0.2+, NOT the old `google-generativeai`).
* **GCP SDKs:** `google-cloud-logging`, `google-cloud-monitoring`.

### File 1: `server.py` Requirements
Create a FastMCP server named "GCP Observability". Implement two tools using `google-cloud` libraries.
1.  `get_recent_errors(service_name: str, hours: int = 1)`: Queries GCP Logging for entries with severity >= ERROR. Returns a text summary.
2.  `get_metric_stats(metric_type: str, hours: int = 1)`: Queries GCP Monitoring for a specific metric type over the last N hours. Returns a text summary of data points.
* *Note:* Use `PROJECT_ID = "your-project-id"` (placeholder) or `os.getenv` for the Project ID.

### File 2: `client.py` Requirements (The Critical Part)
This must be a CLI that runs an interactive chat loop.
1.  **Server Connection:** Use `mcp.client.stdio.stdio_client` to launch `server.py` as a subprocess.
2.  **Tool Discovery:** Call `session.list_tools()` to get available tools from the server.
3.  **Schema Translation:** Write a helper function to convert the MCP tool schema (JSON Schema) into the format expected by `google-genai` (FunctionDeclaration).
    * *Hint:* The Gemini SDK expects `name`, `description`, and `parameters` (which is the input schema).
4.  **The Chat Loop:**
    * Initialize the Gemini Client: `client = genai.Client(api_key=...)`.
    * Start a chat session using `client.chats.create(model='gemini-2.0-flash-exp')` (or `gemini-1.5-pro`).
    * **Tool Execution Loop:**
        * When Gemini returns a `function_call`, you must capture the function name and arguments.
        * Execute the tool on the MCP server using `session.call_tool()`.
        * Send the result back to Gemini using a `function_response` part.
        * Get the final text response.

### Output
Provide the following files:
1.  `requirements.txt` (include `mcp`, `google-genai`, `google-cloud-logging`, `google-cloud-monitoring`).
2.  `server.py`
3.  `client.py`
