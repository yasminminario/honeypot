
## 4.3 Data Flow and Interfaces

The flow below follows the components and connections in the planned software architecture. It describes intended behavior only; the system and tests have not been deployed or executed.

1. **Authorized test interactions** enter the **Isolated Honeypot Service** inside the isolated honeypot/test area.
2. The service records interactions as events and service-generated logs, then sends them to the **Event/Log Collector**.
3. The collector normalizes the incoming records into structured events and sends them to **Log Storage**.
4. **Analysis/Processing** reads the stored records, filters and analyzes them, and produces report-ready findings.
5. **Web Dashboard & Reports** presents the findings to authorized users and may provide reports.
6. Optionally, **Analysis/Processing** can send results to **Optional AI Grouping** for grouping or summarization; any grouped findings can be presented by **Web Dashboard & Reports**. This optional step is not required.

| From component | To component | Data exchanged | Example format |
|---|---|---|---|
| Authorized test interactions | Isolated Honeypot Service | Authorized test traffic and interactions | Proposed: test request/interaction; protocol TBD |
| Isolated Honeypot Service | Event/Log Collector | Events and service-generated logs | Proposed: JSON event or log record |
| Event/Log Collector | Log Storage | Structured events | Proposed: JSON event |
| Log Storage | Analysis/Processing | Stored records | Proposed: stored JSON events |
| Analysis/Processing | Web Dashboard & Reports | Report-ready findings | Proposed: JSON results; report format TBD |
| Analysis/Processing | Optional AI Grouping (optional) | Analysis results for optional grouping | Proposed: JSON results |
| Optional AI Grouping (optional) | Web Dashboard & Reports | Optional grouped findings | Proposed: JSON findings |

All formats and protocols in this table are examples, not selected interface specifications.

### Software boundaries

- Accept only controlled, authorized test interactions in the isolated honeypot/test area.
- Restrict access to stored logs and reports to authorized project users.
- Do not allow the honeypot or its test traffic to reach unrelated systems.
- Do not expose the honeypot or its services to campus or third-party networks.

## 4.4 Runtime Assumptions

The planned software is expected to run on an existing team computer using virtual machines or an equivalent approved environment.
The exact operating system, host capacity, and deployment choice are TBD.
No dedicated hardware construction or purchase is assumed.
The deployment environment and test plan require confirmation with the academic supervisor.
