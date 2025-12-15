#!/usr/bin/env python3
"""
MCP Server: GCP Observability

Provides tools for fetching Google Cloud Platform logs and metrics
via the Model Context Protocol.
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Any

from mcp.server.fastmcp import FastMCP
from google.cloud import logging as gcp_logging
from google.cloud import monitoring_v3
from google.protobuf.json_format import MessageToDict

# Configuration
PROJECT_ID = os.getenv("GCP_PROJECT_ID", "gcp-postmasters")

# Initialize FastMCP server
mcp = FastMCP("GCP Observability")


def _format_timestamp(ts: Any) -> str:
    """Format a timestamp for display."""
    if hasattr(ts, "isoformat"):
        return ts.isoformat()
    return str(ts)


@mcp.tool()
def get_recent_errors(service_name: str, hours: int = 1) -> str:
    """
    Fetches recent error logs from Google Cloud Logging.

    Args:
        service_name: The GCP service name to filter logs (e.g., 'cloudrun.googleapis.com', 
                      'cloudfunctions.googleapis.com', 'appengine.googleapis.com', or a custom service).
        hours: Number of hours to look back (default: 1).

    Returns:
        A text summary of error log entries found.
    """
    try:
        client = gcp_logging.Client(project=PROJECT_ID)

        # Calculate time range
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(hours=hours)

        # Build the filter query
        # Severity >= ERROR includes ERROR, CRITICAL, ALERT, EMERGENCY
        filter_str = (
            f'severity >= ERROR '
            f'AND resource.type="{service_name}" '
            f'AND timestamp >= "{start_time.isoformat()}" '
            f'AND timestamp <= "{end_time.isoformat()}"'
        )

        # Alternative filter if service_name is a log name pattern
        if "googleapis.com" not in service_name:
            filter_str = (
                f'severity >= ERROR '
                f'AND (resource.labels.service_name="{service_name}" '
                f'OR labels.service="{service_name}" '
                f'OR resource.labels.function_name="{service_name}") '
                f'AND timestamp >= "{start_time.isoformat()}" '
                f'AND timestamp <= "{end_time.isoformat()}"'
            )

        # Fetch log entries
        entries = list(client.list_entries(filter_=filter_str, max_results=50))

        if not entries:
            return f"No error logs found for '{service_name}' in the last {hours} hour(s)."

        # Format the results
        lines = [
            f"Found {len(entries)} error log(s) for '{service_name}' in the last {hours} hour(s):",
            "-" * 60
        ]

        for i, entry in enumerate(entries, 1):
            timestamp = _format_timestamp(entry.timestamp) if entry.timestamp else "N/A"
            severity = entry.severity if entry.severity else "UNKNOWN"
            payload = entry.payload if entry.payload else "No message"
            
            # Handle different payload types
            if isinstance(payload, dict):
                message = payload.get("message", payload.get("textPayload", str(payload)))
            else:
                message = str(payload)

            # Truncate long messages
            if len(message) > 500:
                message = message[:500] + "..."

            lines.append(f"\n[{i}] {timestamp}")
            lines.append(f"    Severity: {severity}")
            lines.append(f"    Message: {message}")

        return "\n".join(lines)

    except Exception as e:
        return f"Error fetching logs: {type(e).__name__}: {str(e)}"


@mcp.tool()
def get_metric_stats(metric_type: str, hours: int = 1) -> str:
    """
    Fetches metric statistics from Google Cloud Monitoring.

    Args:
        metric_type: The full metric type path (e.g., 'compute.googleapis.com/instance/cpu/utilization',
                     'run.googleapis.com/request_count', 'cloudfunctions.googleapis.com/function/execution_count').
        hours: Number of hours to look back (default: 1).

    Returns:
        A text summary of the metric data points.
    """
    try:
        client = monitoring_v3.MetricServiceClient()
        project_name = f"projects/{PROJECT_ID}"

        # Calculate time interval
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(hours=hours)

        # Create the time interval
        interval = monitoring_v3.TimeInterval(
            start_time=start_time,
            end_time=end_time,
        )

        # Build the request
        request = monitoring_v3.ListTimeSeriesRequest(
            name=project_name,
            filter=f'metric.type="{metric_type}"',
            interval=interval,
            view=monitoring_v3.ListTimeSeriesRequest.TimeSeriesView.FULL,
        )

        # Fetch time series data
        results = list(client.list_time_series(request=request))

        if not results:
            return f"No data found for metric '{metric_type}' in the last {hours} hour(s)."

        # Format the results
        lines = [
            f"Metric: {metric_type}",
            f"Time Range: {start_time.isoformat()} to {end_time.isoformat()}",
            f"Found {len(results)} time series:",
            "-" * 60
        ]

        for series_idx, series in enumerate(results, 1):
            # Extract resource labels for identification
            resource_labels = dict(series.resource.labels)
            metric_labels = dict(series.metric.labels)
            
            resource_info = ", ".join(f"{k}={v}" for k, v in resource_labels.items())
            if metric_labels:
                metric_info = ", ".join(f"{k}={v}" for k, v in metric_labels.items())
                resource_info = f"{resource_info} | {metric_info}"

            lines.append(f"\n[Series {series_idx}] {resource_info}")
            lines.append(f"  Resource Type: {series.resource.type}")
            lines.append(f"  Value Type: {series.value_type.name}")
            lines.append(f"  Points: {len(series.points)}")

            # Show statistics
            if series.points:
                values = []
                for point in series.points:
                    # Extract value based on type
                    value = None
                    if point.value.double_value is not None:
                        value = point.value.double_value
                    elif point.value.int64_value is not None:
                        value = point.value.int64_value
                    elif point.value.bool_value is not None:
                        value = 1 if point.value.bool_value else 0
                    
                    if value is not None:
                        values.append(value)

                if values:
                    avg_val = sum(values) / len(values)
                    min_val = min(values)
                    max_val = max(values)
                    lines.append(f"  Stats - Avg: {avg_val:.4f}, Min: {min_val:.4f}, Max: {max_val:.4f}")

                # Show latest data points (up to 5)
                lines.append("  Recent Points:")
                for point in list(series.points)[:5]:
                    ts = point.interval.end_time
                    timestamp = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)
                    
                    value = (
                        point.value.double_value or 
                        point.value.int64_value or 
                        point.value.bool_value or 
                        "N/A"
                    )
                    lines.append(f"    {timestamp}: {value}")

        return "\n".join(lines)

    except Exception as e:
        return f"Error fetching metrics: {type(e).__name__}: {str(e)}"


if __name__ == "__main__":
    # Run the MCP server using stdio transport
    mcp.run()

