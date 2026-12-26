
from collections import Counter
from datetime import datetime, timezone


class LogAnalyser:

    def analyse_logs(self, log_lines):
        """Analyse technical logs and identify repeated failures."""

        critical_logs = []
        error_logs = []
        warning_logs = []
        info_logs = []

        for line in log_lines:
            log = line.strip()

            if not log:
                continue

            upper_log = log.upper()

            if "CRITICAL" in upper_log:
                critical_logs.append(log)
            elif "ERROR" in upper_log:
                error_logs.append(log)
            elif "WARNING" in upper_log or "WARN" in upper_log:
                warning_logs.append(log)
            elif "INFO" in upper_log:
                info_logs.append(log)

        # Extract error messages without timestamps
        error_messages = []

        for error in error_logs:
            parts = error.split("ERROR", 1)

            if len(parts) == 2:
                error_messages.append(parts[1].strip())

        # Identify repeated errors
        error_counts = Counter(error_messages)

        repeated_errors = [
            {
                "error": error,
                "count": count
            }
            for error, count in error_counts.items()
            if count > 1
        ]

        # Determine overall severity
        if critical_logs:
            severity = "Critical"
        elif error_logs:
            severity = "High"
        elif warning_logs:
            severity = "Medium"
        else:
            severity = "Low"

        return {
            "report_id": (
                "LOG-" +
                datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
            ),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "severity": severity,
            "total_logs": len(log_lines),
            "critical_count": len(critical_logs),
            "error_count": len(error_logs),
            "warning_count": len(warning_logs),
            "info_count": len(info_logs),
            "critical_logs": critical_logs,
            "error_logs": error_logs,
            "warning_logs": warning_logs,
            "repeated_errors": repeated_errors,
            "status": "Analysis completed"
        }


if __name__ == "__main__":

    analyser = LogAnalyser()

    sample_logs = [
        "2026-12-26 09:00:01 INFO Service monitoring started",
        "2026-12-26 09:01:12 WARNING High network latency detected",
        "2026-12-26 09:02:15 ERROR Router connection failed",
        "2026-12-26 09:02:30 ERROR Router connection failed",
        "2026-12-26 09:03:10 CRITICAL Network service outage detected",
        "2026-12-26 09:04:00 INFO Monitoring continues"
    ]

    result = analyser.analyse_logs(sample_logs)

    print("\nLOG ANALYSIS REPORT")
    print("=" * 50)

    for key, value in result.items():
        print(f"{key}: {value}")
