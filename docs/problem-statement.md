# CyberBee — Project Vision and Problem Statement


## Project Proposal

### Purpose

Develop an advanced honeypot or honeynet environment that attracts, records, and analyzes malicious activity for educational and research purposes. The system should help students observe attacker behavior, tactics, and patterns in a controlled environment.

Développez un environnement honeypot ou honeynet avancé qui attire, enregistre et analyse les activités malveillantes à des fins éducatives et de recherche. Le système devrait aider les élèves à observer le comportement, les tactiques et les habitudes des attaquants dans un environnement contrôlé.

### Expected Product / Solution

A prototype honeypot or small honeynet with logging, traffic capture, behavior analysis, and reporting. It should present attack information in a way that supports investigation and learning.

### Core Features

The system should emulate selected vulnerable services, capture attacker interactions, store artifacts safely, and classify or visualize attack behavior. An advanced version could add deception techniques, attacker fingerprinting, or AI-assisted clustering of attack patterns.

### Team Members

| Name | Email | Role |
| --- | --- | --- |
| Minario, Yasmin | yasmin.ingridsilvaminario@edu.ece.fr | PM |
| Choudhary, Omprakash | Omprakash.choudhary@edu.ece.fr | Member |
| Parmar, Amishaben | parmar.amishabenmerubhai@edu.ece.fr | Member |
| Hun, Krisha | krishamehulbhai.hun@edu.ece.fr | Member |
| Aliyu, Abdulkadir | Abdulkadz003@gmail.com | Member |
| Bansal, Sarthak | sarthak.bansal@edu.ece.fr | Member |

### Success Criteria, Constraints & Boundaries

**Success criteria:** The platform successfully attracts and records attack activity in a controlled setting, preserves useful forensic data, and produces analysis that students can interpret. It should support both observation and post-event learning.

**Constraints & Boundaries:** Strong containment is essential. The prototype must ensure the honeypot cannot be used as a pivot point into other systems and should comply with school cybersecurity and legal policies.

## Project Vision Statement

### Problem Statement

Cyberattacks pose significant risks to digital infrastructures, affecting businesses, public institutions and individuals worldwide. According to the ENISA Threat Landscape 2025 report, 4,875 cybersecurity incidents were analyzed across the European Union between July 2024 and June 2025 (ENISA, 2025). Similarly, Verizon's 2025 Data Breach Investigations Report examined 22,052 security incidents, including 12,195 confirmed data breaches across 139 countries (Verizon, 2025).

These figures highlight the relevance of understanding cyber threats and the techniques used by attackers. However, studying malicious behavior in real environments presents practical and security challenges, particularly when attempting to observe attack techniques without exposing legitimate systems to unnecessary risks.

This creates a need for controlled environments where cyberattacks can be safely observed and analyzed, providing practical insights that complement theoretical cybersecurity knowledge.

### Project Vision

CyberBee's vision is to bridge the gap between theoretical cybersecurity knowledge and practical threat investigation by turning malicious activity into an understandable and explorable learning experience.

Rather than presenting isolated technical logs, CyberBee aims to help users understand how an attack unfolds: which services are targeted, what actions are attempted and how suspicious interactions develop over time.

The goal is to make real-world attack behavior more accessible for cybersecurity education and research, allowing users to move beyond simply identifying suspicious events toward investigating and interpreting them.

### Proposed Approach

CyberBee will be developed as a software platform connected to a controlled honeypot or small honeynet environment, where selected services will simulate potential targets and record malicious interactions.

The collected information will be organized into an analysis interface, allowing users to explore attack events, examine sequences of activity and identify recurring behaviors. Reports and visual representations will help translate technical evidence into insights that can be interpreted and discussed.

The platform will prioritize secure isolation and reliable data collection. Depending on project feasibility, AI-assisted techniques may also be explored to support the grouping and identification of similar attack patterns.

### Target Audience & Expected Impact

The platform is primarily intended for cybersecurity students, educators and researchers who wish to investigate attacker behavior in a safe and controlled setting.

By offering access to recorded attack interactions and structured analysis, CyberBee aims to make practical cybersecurity investigation more accessible, improve the understanding of attack techniques and support evidence-based learning and research.

## References

- European Union Agency for Cybersecurity. (2025). *ENISA Threat Landscape 2025*. https://www.enisa.europa.eu/publications/enisa-threat-landscape-2025
- Verizon. (2025). *2025 Data Breach Investigations Report*. https://www.verizon.com/business/resources/T1f8/reports/2025-dbir-data-breach-investigations-report.pdf
