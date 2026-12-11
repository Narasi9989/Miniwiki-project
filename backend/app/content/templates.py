"""Built-in knowledge templates (Runbook, SOP, Troubleshooting, Onboarding, Architecture).

Templates are Markdown skeletons with [TODO] placeholders. They are also given to the AI draft
generator so generated drafts follow the same structure.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Template:
    key: str
    name: str
    description: str
    icon: str
    category_hint: str
    tags: list[str] = field(default_factory=list)
    title_placeholder: str = ""
    content: str = ""


TEMPLATES: list[Template] = [
    Template(
        key="runbook",
        name="Runbook",
        description="Step-by-step operational procedure for a recurring task or incident response.",
        icon="activity",
        category_hint="DevOps",
        tags=["runbook", "operations"],
        title_placeholder="Runbook: [Service] - [Procedure]",
        content="""## Overview
[TODO: One paragraph: what this runbook does and when to use it.]

| | |
|---|---|
| **Service** | [TODO] |
| **Owner team** | [TODO] |
| **Severity / urgency** | [TODO] |
| **Estimated time** | [TODO] |

## Prerequisites
- [ ] Access to [TODO: system / dashboard]
- [ ] Permissions: [TODO]
- [ ] Tools installed: [TODO]

## Procedure
1. **[TODO: Step name]** - [TODO: what to do]
   ```bash
   # command
   ```
   Expected result: [TODO]
2. **[TODO: Step name]** - [TODO]
3. **Verify** - [TODO: how to confirm success, e.g. dashboard link or health check]

## Rollback
1. [TODO: How to undo the change safely]

## Escalation
- Primary: [TODO: on-call rotation / channel]
- Secondary: [TODO]

## Related
- [TODO: link to related runbooks or architecture docs]
""",
    ),
    Template(
        key="sop",
        name="Standard Operating Procedure",
        description="Repeatable business process with roles, inputs, steps and compliance notes.",
        icon="list",
        category_hint="",
        tags=["sop", "process"],
        title_placeholder="SOP: [Process name]",
        content="""## Purpose
[TODO: Why this procedure exists and what outcome it guarantees.]

## Scope
- **Applies to:** [TODO: teams / roles]
- **Does not cover:** [TODO]

## Roles & responsibilities
| Role | Responsibility |
|---|---|
| [TODO: Requester] | [TODO] |
| [TODO: Approver] | [TODO] |

## Procedure
1. [TODO: Step]
2. [TODO: Step]
3. [TODO: Step]

## Inputs & outputs
- **Inputs:** [TODO: forms, data, approvals]
- **Outputs:** [TODO: records, notifications]

## Compliance & records
- Retention: [TODO]
- Audit evidence: [TODO]

## Revision notes
- [TODO: what changed in this version]
""",
    ),
    Template(
        key="troubleshooting",
        name="Troubleshooting Guide",
        description="Symptoms, likely causes and verified fixes for a known problem.",
        icon="alert",
        category_hint="Engineering",
        tags=["troubleshooting", "faq"],
        title_placeholder="Troubleshooting: [Problem summary]",
        content="""## Symptoms
- [TODO: What the user sees - error messages, screenshots, behaviour]

## Affected systems
- [TODO: Services, versions, environments]

## Quick check
> Try this first: [TODO: the single most common fix]

## Causes & fixes
### Cause 1: [TODO]
**How to confirm:** [TODO]

**Fix:**
1. [TODO]

### Cause 2: [TODO]
**How to confirm:** [TODO]

**Fix:**
1. [TODO]

## Still stuck?
- Collect: [TODO: logs, request ids, timestamps]
- Contact: [TODO: team / channel]
""",
    ),
    Template(
        key="onboarding",
        name="Onboarding Guide",
        description="Week-by-week plan, access checklist and key contacts for new team members.",
        icon="users",
        category_hint="Onboarding",
        tags=["onboarding", "checklist"],
        title_placeholder="Onboarding: [Team / Role]",
        content="""## Welcome
[TODO: A short welcome and what this team does.]

## Before day one
- [ ] Laptop and accounts requested
- [ ] Added to [TODO: channels / mailing lists]

## Week 1 - Get set up
- [ ] Access: [TODO: systems]
- [ ] Read: [TODO: link key articles]
- [ ] Meet: your onboarding buddy [TODO]

## Week 2 - First contribution
- [ ] [TODO: a small, well-scoped first task]

## Key contacts
| Topic | Person / channel |
|---|---|
| [TODO] | [TODO] |

## Glossary
- **[TODO term]** - [TODO definition]
""",
    ),
    Template(
        key="architecture",
        name="Architecture Decision / Overview",
        description="System context, components, data flow and the decisions behind them.",
        icon="layers",
        category_hint="Engineering",
        tags=["architecture", "design"],
        title_placeholder="Architecture: [System name]",
        content="""## Context
[TODO: The problem this system solves and its constraints.]

## Goals & non-goals
- **Goals:** [TODO]
- **Non-goals:** [TODO]

## Components
| Component | Responsibility | Owner |
|---|---|---|
| [TODO] | [TODO] | [TODO] |

## Data flow
1. [TODO: Request enters via ...]
2. [TODO]

## Key decisions
### Decision: [TODO]
- **Options considered:** [TODO]
- **Chosen because:** [TODO]
- **Consequences:** [TODO]

## Operations
- Monitoring: [TODO]
- Scaling: [TODO]
- Failure modes: [TODO]

## References
- [TODO]
""",
    ),
]

BY_KEY: dict[str, Template] = {t.key: t for t in TEMPLATES}
