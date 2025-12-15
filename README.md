# MCP GCP Observability with Gemini

A local **Model Context Protocol (MCP)** application that integrates Google Cloud Platform observability tools with Google Gemini AI.

## Architecture

```
┌─────────────────┐         ┌─────────────────┐         ┌─────────────────┐
│                 │  MCP    │                 │  APIs   │                 │
│   client.py     │◄───────►│   server.py     │◄───────►│  GCP Logging    │
│   (Gemini AI)   │  stdio  │   (FastMCP)     │         │  GCP Monitoring │
│                 │         │                 │         │                 │
└─────────────────┘         └─────────────────┘         └─────────────────┘
```

## Prerequisites

1. **Python 3.10+**
2. **Google Cloud Project** with Logging and Monitoring APIs enabled
3. **GCP Authentication** configured (Application Default Credentials)
4. **Gemini API Key**

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure GCP Authentication

```bash
# Option A: Use gcloud CLI (recommended for local development)
gcloud auth application-default login

# Option B: Use a service account key
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/service-account-key.json"
```

### 3. Set Environment Variables

```bash
# Required: Your Gemini API key
export GEMINI_API_KEY="your-gemini-api-key"

# Required: Your GCP project ID
export GCP_PROJECT_ID="your-gcp-project-id"

# Optional: Choose a different Gemini model
export GEMINI_MODEL="gemini-2.0-flash-exp"  # default
# export GEMINI_MODEL="gemini-1.5-pro"
```

## Usage

### Run the Client

```bash
python client.py
```

This will:
1. Start the MCP server (`server.py`) as a subprocess
2. Connect to Gemini AI
3. Present an interactive chat interface

### Example Conversations

```
🧑 You: Are there any errors in my Cloud Run service "my-api" in the last 2 hours?

🔧 Calling tool: get_recent_errors
   Arguments: {"service_name": "my-api", "hours": 2}

🤖 Gemini: I found 3 error logs in the last 2 hours. The main issues are...
```

```
🧑 You: What's the CPU utilization trend for my Compute Engine instances?

🔧 Calling tool: get_metric_stats
   Arguments: {"metric_type": "compute.googleapis.com/instance/cpu/utilization", "hours": 1}

🤖 Gemini: The CPU utilization across your instances shows...
```

## Available Tools

### `get_recent_errors`

Fetches error logs (severity >= ERROR) from GCP Cloud Logging.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `service_name` | string | required | GCP service or resource name |
| `hours` | int | 1 | Hours to look back |

**Example service names:**
- `cloudrun.googleapis.com` - Cloud Run
- `cloudfunctions.googleapis.com` - Cloud Functions
- `gae_app` - App Engine
- Custom service names for your resources

### `get_metric_stats`

Fetches metric statistics from GCP Cloud Monitoring.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `metric_type` | string | required | Full metric type path |
| `hours` | int | 1 | Hours to look back |

**Example metric types:**
- `compute.googleapis.com/instance/cpu/utilization`
- `compute.googleapis.com/instance/disk/read_bytes_count`
- `run.googleapis.com/request_count`
- `run.googleapis.com/container/cpu/utilizations`
- `cloudfunctions.googleapis.com/function/execution_count`
- `cloudfunctions.googleapis.com/function/execution_times`

## Project Structure

```
mcp-gcp-hello-world/
├── README.md
├── requirements.txt
├── server.py          # MCP server with GCP tools
└── client.py          # CLI client with Gemini integration
```

## Troubleshooting

### "GEMINI_API_KEY environment variable is not set"

Make sure you've exported the API key:
```bash
export GEMINI_API_KEY="your-api-key"
```

### "Error fetching logs: PermissionDenied"

1. Ensure your GCP project has the Logging API enabled
2. Verify your authentication:
   ```bash
   gcloud auth application-default print-access-token
   ```

### "No data found for metric"

- Verify the metric type path is correct
- Check that the metric exists in your project
- Ensure there's data within the specified time range

## Development

### Test the Server Standalone

```bash
# The server runs via stdio, but you can test imports
python -c "import server; print('Server imports OK')"
```

### Extend with New Tools

Add new tools to `server.py` using the `@mcp.tool()` decorator:

```python
@mcp.tool()
def my_new_tool(param: str) -> str:
    """Tool description."""
    return "result"
```

The client will automatically discover new tools on startup.

