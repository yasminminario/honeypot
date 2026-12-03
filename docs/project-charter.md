# CyberBee — Project Charter

Intelligent Honeypot & Honeynet Analysis Platform PROJECT CHARTER Change from original project vision In the original Project Vision, CyberBee was primarily designed for students, educators and researchers, focusing on cybersecurity education and the analysis of attacker behavior in a controlled environment. However, the project team has since decided to expand its target audience to include enterprises. In addition to its original educational purpose, CyberBee will now also aim to support cybersecurity training within companies, allowing security professionals to explore attack scenarios, analyze malicious activities and develop practical investigation skills.

## 1. Introduction and Charter Purpose

This Project Charter establishes the framework for the CyberBee project by defining its objectives, scope, key stakeholders, responsibilities and overall management approach. It provides a common reference for team coordination, collaborative decision-making and alignment throughout the project lifecycle. As an academic project, the charter outlines the team's shared understanding of its goals and expectations.

## 2. Project Overview and Authorization

| Field |  | Entry |
| --- | --- | --- |
| Project name | CyberBee — Intelligent Honeypot & Honeynet Analysis Platform |  |
| Project ID |  | P2027-5 |
| Project manager | Yasmin Minario |  |
| Academic institution / course |  | ECE Paris – Practice Based Project |
| Academic Supervisor | Mark Gray |  |
| Project goal |  | Develop a prototype honeypot or honeynet analysis platform that captures and analyzes malicious activity in a controlled environment, supporting practical cybersecurity education for students and professional cybersecurity training within enterprises. |
| High-level scope | Design and develop a controlled honeypot or small honeynet prototype capable of collecting and analyzing attacker interactions, generating reports and supporting data export and investigation activities for educational and enterprise training purposes. The proposed solution also includes AI-assisted attack classification or clustering, subject to technical feasibility. The deployment infrastructure and environment remain to be determined. |  |
| Project start / end |  | October 12, 2026 – December 18, 2026 |
| Approval authority | Academic supervisor / academic instructor — formal approval to be confirmed |  |

## 3. Project Purpose and Business Case

### 3.1 Cybersecurity problem and evidence
Cyberattacks are becoming more common and complex. Students often lack practical experience in understanding how attacks happen, while researchers and security teams need safe ways to study attacker behaviour. According to ENISA Threat Landscape 2025, DDoS attacks represented 77% of reported incidents, while ransomware remained one of the most impactful threats in Europe. The Verizon DBIR 2025 also reported that vulnerability exploitation increased by 34%, showing the importance of understanding how attackers access systems.

CyberBee aims to provide a safe, controlled environment to observe, record and analyse cyberattacks without putting real systems at risk. For students, it supports practical learning; for researchers and security teams, it supports observation and the study of attack patterns. These reports show the importance of cybersecurity, not guaranteed market demand for CyberBee. 

### 3.2 Target Users and Value Proposition

![Charter table, page 2, table 1](img/charter-table-p02-01.png)

### 3.3 Strategic justification and business model hypotheses
CyberBee aims to provide one platform for cybersecurity education, research and training-oriented investigation. The same core system can record and analyse attacks while offering different learning or analysis workflows. Possible adopters include universities, research institutions, cybersecurity training centres and private companies. Potential business models include open-source distribution, licensing, training and support services, or academic partnerships. These options remain hypothetical; hosting, development, maintenance, security testing and support costs, as well as competition from existing tools, must be considered before future adoption.

### 3.4 Alternatives and differentiation

![Charter table, page 2, table 2](img/charter-table-p02-02.png)

## 4. Business and Strategic Analysis

4.1 SWOT matrix

![Swot Analysis](img/swot-analysis.png)

*Figure 1 — CyberBee SWOT Analysis. Developed by the project team based on internal project assumptions and external cybersecurity references (ENISA, 2026; NIST, 2024; Cowrie Project, n.d.; Deutsche Telekom Security, n.d.; DinoTools, n.d.; European Commission, n.d.)* 

The SWOT analysis highlights CyberBee's potential to support both academic and corporate cybersecurity training through practical attack investigation. Its main challenges include the team's limited technical experience, infrastructure uncertainties and security requirements. The project will therefore prioritize a secure and functional MVP, with advanced features subject to feasibility. 

### 4.2 Market, feasibility and adoption assumptions
CyberBee addresses the need for practical cybersecurity education and professional training. The European Cybersecurity Skills Framework (ENISA, n.d.) highlights the importance of developing cybersecurity competencies, supporting the relevance of hands-on learning solutions. While the platform initially targets students and researchers, its potential use in enterprise training broadens its applications, although corporate demand has not yet been validated. From a feasibility perspective, the project will primarily rely on existing computers and free or open-source tools, reducing development costs. The team plans to use isolated honeypots, controlled attack simulations and public cybersecurity datasets to support testing and analysis. However, the deployment environment and minimum data requirements remain to be defined, and the team's limited cybersecurity experience may present technical challenges. Initial validation may involve ECE students, professors and researchers, who could evaluate the platform's usability and educational value. Adoption will depend on accessible documentation, clear investigation workflows and reliable analysis results. The project will prioritize a manageable MVP while ensuring secure isolation, appropriate data handling and compliance with institutional and legal requirements.

## 5. Project Objectives and Measurable Success Criteria

Project objective SMART metric and validation method Acceptance owner

![Charter table, page 4, table 1](img/charter-table-p04-01.png)

## 6. High-Level Project Description and Solution Concept

CyberBee is an intelligent honeypot and honeynet analysis platform designed to support cybersecurity education, academic research and professional cybersecurity training within enterprises. The prototype will allow users to observe, collect and analyse potentially malicious activity within a controlled environment. An isolated honeypot will simulate selected network services and record connection attempts, traffic information and security event logs. The platform will securely store relevant attack artifacts and organise the collected data to support investigations and identification of suspicious patterns. A web-based interface will offer event filters, attack timelines and reports for educational and enterprise training scenarios. AI-assisted clustering and behavioral fingerprinting are optional enhancements depending on feasibility. The deployment approach—local virtual machines, institutional laboratory infrastructure or secure cloud hosting—remains undecided and subject to the required approvals.

## 7. Project Scope, Boundaries and Key Deliverables

### 7.1 In scope / out of scope

![Charter table, page 4, table 2](img/charter-table-p04-02.png)

### 7.2 Key deliverables

![Charter table, page 4, table 3](img/charter-table-p04-03.png)

![Charter table, page 5, table 1](img/charter-table-p05-01.png)

## 8. Key Stakeholders, Roles and Responsibilities

CyberBee involves the project team, academic supervisor, intended users and any infrastructure owners supporting the testing environment. Enterprise evaluators and infrastructure contacts remain subject to confirmation.

![Charter table, page 5, table 2](img/charter-table-p05-02.png)

### 8.1 Stakeholder engagement plan 
The proposed engagement plan uses fortnightly team meetings, WhatsApp for routine coordination, GitHub Projects for task tracking and shared Word documentation. Additional reviews take place when academic guidance, deployment authorization or user feedback is required.

![Charter table, page 5, table 3](img/charter-table-p05-03.png)

![Charter table, page 6, table 1](img/charter-table-p06-01.png)

## 9. Timeline, Milestones and Dependencies

![Charter table, page 6, table 2](img/charter-table-p06-02.png)

## 10. Assumptions, Constraints and Dependencies

![Charter table, page 6, table 3](img/charter-table-p06-03.png)

![Charter table, page 7, table 1](img/charter-table-p07-01.png)

## 11. Project Organization, Authority and Governance

### 11.1 Sponsor and Project Manager authority 
The Project Sponsor has not yet been mapped. Mark Gray, the academic supervisor, provides guidance and evaluates project deliverables but does not directly manage the team's decisions. Yasmin Minario serves as the Project Manager, responsible for coordinating tasks, organizing team meetings, monitoring progress and facilitating communication between the team and the academic supervisor. Decisions about scope, priorities or deliverables are made collectively by consensus; the Project Manager has no unilateral decision-making authority or independent control over budget or institutional resources. Matters requiring academic clarification or authorization are referred to the supervisor. 

### 11.2 Working methodology, communication and change control 
CyberBee will follow an Agile/Scrum approach, organized into two-week sprints with incremental deliverables. Team meetings will take place every two weeks to review progress, discuss challenges and plan upcoming activities. GitHub Projects will manage the backlog and tasks; WhatsApp will support communication; Word Online will store documents; and GitHub will hold source code. Material changes will be agreed through team consensus and reflected in the backlog and documentation. The team reviews deliverables before academic submission, with the PM coordinating unresolved blockers and questions for the supervisor.

## 12. Budget and Resource Plan

All amounts are estimates; no funding is approved and the sponsor remains TBD. The plan assumes a ten-week project, from 12 October to 18 December 2026, using existing computers and free or open-source tools.

![Charter table, page 7, table 2](img/charter-table-p07-02.png)

Sensitivity: an unavailable cloud option increases dependency on local VMs; a larger VPS or higher log volume could increase costs. These are planning assumptions, not approved expenditures. 12.1 People, infrastructure and access requirements Six project members are expected to work in fortnightly sprints, with an indicative effort of approximately five hours per person per week (about 300 person-hours over ten weeks). Roles for honeypot infrastructure, logging, dashboard/reporting and security validation remain to be confirmed. The likely primary environment is isolated local virtual machines, with university or cloud

alternatives subject to authorization. GitHub Projects, GitHub, Word Online and WhatsApp support project work. Collected logs and artifacts require access controls and privacy safeguards consistent with institutional requirements and applicable rules.

## 13. High-Level Risks and Risk Management

The six priority risks below retain the likelihood and impact assessments from the submitted team risk register and match the risk IDs and positions shown in the revised probability–impact matrix. Ratings are preliminary planning assessments.

![Charter table, page 8, table 1](img/charter-table-p08-01.png)

### 13.1 Probability-impact matrix 
Likelihood: 1 = rare, 5 = almost certain. Impact: 1 = negligible, 5 = critical. Score = likelihood × impact; 1–5 = low, 6–12 = medium and 15–25 = high.

![Risk Matrix](img/risk-matrix.png)

*Figure 2 — Probability–Impact Risk Matrix. Risk placement: R1 (Impact 5, Likelihood 2); R2 (5, 3); R3 and R4 (4, 3); R5 (3, 4); R6 (4, 4).*

### 13.2 Safety, ethics and privacy risk control
Before testing, the team should verify the required permissions and demonstrate that the honeypot cannot access other institutional or external systems. Network isolation and firewall controls must be documented; any suspected containment breach requires stopping tests and escalating the issue to the responsible supervisor or infrastructure owner. Collected logs and artifacts must be access-controlled and retained only as necessary, and suspicious executable files must not be run on ordinary workstations. Testing must remain within authorized environments and comply with relevant institutional and legal requirements.

## 14. Glossary and References

![Charter table, page 9, table 1](img/charter-table-p09-01.png)

References: European Union Agency for Cybersecurity. (2025). ENISA Threat Landscape 2025. https://www.enisa.europa.eu/publications/enisa-threat-landscape-2025

European Union Agency for Cybersecurity. (2026). ENISA Threat Landscape 2026. https://www.enisa.europa.eu/publications/enisa-threat-landscape-2026 European Union Agency for Cybersecurity. (n.d.). European Cybersecurity Skills Framework (ECSF). https://www.enisa.europa.eu/topics/skills-and-competences/skills-development/european-cybersecurity-skills-frameworkecsf Verizon. (2025). Data Breach Investigations Report 2025. https://www.verizon.com/business/resources/reports/dbir/ National Institute of Standards and Technology. (2024). Building a Cybersecurity and Privacy Learning Program (NIST SP 800-50 Rev. 1). https://doi.org/10.6028/NIST.SP.800-50r1 European Commission. (n.d.). Application of the GDPR. https://commission.europa.eu/law/law-topic/dataprotection/information-business-and-organisations/application-gdpr_en Cowrie Project. (n.d.). Cowrie. https://cowrie.org/ Deutsche Telekom Security. (n.d.). T-Pot. https://github.com/telekom-security/tpotce DinoTools. (n.d.). Dionaea. https://github.com/DinoTools/dionaea
