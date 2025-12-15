#!/usr/bin/env python3
"""
MCP Client: Gemini-powered CLI for GCP Observability

An interactive chat interface that connects to the MCP server
and uses Google Gemini for intelligent responses.
"""

import asyncio
import json
import os
import sys
from contextlib import asynccontextmanager
from typing import Any

from mcp import ClientSession
from mcp.client.stdio import stdio_client, StdioServerParameters
from google import genai
from google.genai import types


# Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash-exp")
SERVER_SCRIPT = os.path.join(os.path.dirname(__file__), "server.py")


def convert_mcp_tool_to_gemini(mcp_tool: Any) -> types.Tool:
    """
    Convert an MCP tool schema to a Gemini FunctionDeclaration.

    MCP tools have:
        - name: str
        - description: str
        - inputSchema: dict (JSON Schema)

    Gemini expects:
        - FunctionDeclaration with name, description, parameters
    """
    # Extract the input schema from MCP tool
    input_schema = mcp_tool.inputSchema if hasattr(mcp_tool, "inputSchema") else {}
    
    # Build the parameters schema for Gemini
    # Gemini expects a simplified schema format
    parameters = None
    if input_schema and input_schema.get("properties"):
        parameters = {
            "type": "object",
            "properties": {},
            "required": input_schema.get("required", [])
        }
        
        for prop_name, prop_schema in input_schema.get("properties", {}).items():
            # Map JSON Schema types to Gemini types
            prop_type = prop_schema.get("type", "string")
            gemini_prop = {
                "type": prop_type.upper() if prop_type in ["string", "number", "integer", "boolean", "array", "object"] else "STRING",
                "description": prop_schema.get("description", "")
            }
            
            # Handle default values in description if present
            if "default" in prop_schema:
                gemini_prop["description"] += f" (default: {prop_schema['default']})"
            
            parameters["properties"][prop_name] = gemini_prop

    # Create the FunctionDeclaration
    func_decl = types.FunctionDeclaration(
        name=mcp_tool.name,
        description=mcp_tool.description or f"Tool: {mcp_tool.name}",
        parameters=parameters
    )

    return types.Tool(function_declarations=[func_decl])


def merge_gemini_tools(tools: list[types.Tool]) -> types.Tool:
    """Merge multiple single-function tools into one Tool with multiple declarations."""
    all_declarations = []
    for tool in tools:
        if tool.function_declarations:
            all_declarations.extend(tool.function_declarations)
    return types.Tool(function_declarations=all_declarations)


async def execute_tool_call(
    session: ClientSession,
    function_name: str,
    function_args: dict[str, Any]
) -> str:
    """Execute a tool call on the MCP server and return the result."""
    try:
        result = await session.call_tool(function_name, arguments=function_args)
        
        # Extract text content from the result
        if hasattr(result, "content") and result.content:
            text_parts = []
            for content in result.content:
                if hasattr(content, "text"):
                    text_parts.append(content.text)
            return "\n".join(text_parts) if text_parts else str(result)
        
        return str(result)
    except Exception as e:
        return f"Error executing tool '{function_name}': {type(e).__name__}: {str(e)}"


async def chat_loop(session: ClientSession, gemini_client: genai.Client, tools: types.Tool):
    """Run the interactive chat loop."""
    print("\n" + "=" * 60)
    print("GCP Observability Chat (powered by Gemini)")
    print("=" * 60)
    print("Ask questions about your GCP logs and metrics.")
    print("Type 'quit' or 'exit' to end the session.")
    print("=" * 60 + "\n")

    # Chat history for context
    history: list[types.Content] = []

    while True:
        try:
            # Get user input
            user_input = input("\n🧑 You: ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() in ("quit", "exit", "q"):
                print("\nGoodbye! 👋")
                break

            # Add user message to history
            history.append(types.Content(
                role="user",
                parts=[types.Part.from_text(text=user_input)]
            ))

            # Send to Gemini with tools
            response = gemini_client.models.generate_content(
                model=GEMINI_MODEL,
                contents=history,
                config=types.GenerateContentConfig(
                    tools=[tools],
                    temperature=0.7,
                )
            )

            # Process the response - handle potential function calls
            while response.candidates and response.candidates[0].content.parts:
                parts = response.candidates[0].content.parts
                
                # Check if there's a function call
                function_call = None
                text_response = None
                
                for part in parts:
                    if hasattr(part, "function_call") and part.function_call:
                        function_call = part.function_call
                        break
                    elif hasattr(part, "text") and part.text:
                        text_response = part.text

                if function_call:
                    # Extract function details
                    func_name = function_call.name
                    func_args = dict(function_call.args) if function_call.args else {}
                    
                    print(f"\n🔧 Calling tool: {func_name}")
                    print(f"   Arguments: {json.dumps(func_args, indent=2)}")
                    
                    # Execute the tool on MCP server
                    tool_result = await execute_tool_call(session, func_name, func_args)
                    
                    print(f"\n📊 Tool Result Preview:")
                    # Show truncated preview
                    preview = tool_result[:500] + "..." if len(tool_result) > 500 else tool_result
                    print(f"   {preview}")

                    # Add assistant's function call to history
                    history.append(types.Content(
                        role="model",
                        parts=[types.Part.from_function_call(
                            name=func_name,
                            args=func_args
                        )]
                    ))

                    # Add function response to history
                    history.append(types.Content(
                        role="user",
                        parts=[types.Part.from_function_response(
                            name=func_name,
                            response={"result": tool_result}
                        )]
                    ))

                    # Get Gemini's response with the tool result
                    response = gemini_client.models.generate_content(
                        model=GEMINI_MODEL,
                        contents=history,
                        config=types.GenerateContentConfig(
                            tools=[tools],
                            temperature=0.7,
                        )
                    )
                else:
                    # No function call, we have a text response
                    if text_response:
                        print(f"\n🤖 Gemini: {text_response}")
                        
                        # Add assistant response to history
                        history.append(types.Content(
                            role="model",
                            parts=[types.Part.from_text(text=text_response)]
                        ))
                    break

            # Handle case where response has no candidates
            if not response.candidates:
                print("\n🤖 Gemini: I couldn't generate a response. Please try again.")

        except KeyboardInterrupt:
            print("\n\nInterrupted. Goodbye! 👋")
            break
        except Exception as e:
            print(f"\n❌ Error: {type(e).__name__}: {str(e)}")


@asynccontextmanager
async def create_mcp_session():
    """Create and manage the MCP client session."""
    server_params = StdioServerParameters(
        command=sys.executable,  # Use current Python interpreter
        args=[SERVER_SCRIPT],
        env=None  # Inherit environment
    )

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            # Initialize the session
            await session.initialize()
            yield session


async def main():
    """Main entry point."""
    # Validate API key
    if not GEMINI_API_KEY:
        print("❌ Error: GEMINI_API_KEY environment variable is not set.")
        print("   Please set it with: export GEMINI_API_KEY='your-api-key'")
        sys.exit(1)

    # Initialize Gemini client
    gemini_client = genai.Client(api_key=GEMINI_API_KEY)
    
    print("🚀 Starting GCP Observability MCP Client...")
    print(f"   Model: {GEMINI_MODEL}")

    async with create_mcp_session() as session:
        print("✅ Connected to MCP server")

        # Discover available tools
        tools_response = await session.list_tools()
        mcp_tools = tools_response.tools
        
        print(f"📋 Discovered {len(mcp_tools)} tool(s):")
        for tool in mcp_tools:
            print(f"   - {tool.name}: {tool.description[:60]}...")

        # Convert MCP tools to Gemini format
        gemini_tools = [convert_mcp_tool_to_gemini(tool) for tool in mcp_tools]
        merged_tools = merge_gemini_tools(gemini_tools)

        # Start the chat loop
        await chat_loop(session, gemini_client, merged_tools)


if __name__ == "__main__":
    asyncio.run(main())

