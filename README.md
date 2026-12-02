# CloMap: Agentic Cloud Migration Planner

**CSE 598 capstone, Group 2, Arizona State University.** Stakeholder: Ananth Sundararajan Sekar.

CloMap turns a server-discovery CSV and a plain-English request into a validated, explained AWS migration plan:
dependency-safe waves under a per-wave transfer limit, right-sized instances, cost estimates and a risk level for
every server. LLM agents interpret the request, repair sizing problems, draft review notes, explain the plan and
answer questions about it. Deterministic code computes the dependency graph, sizes, prices, risk and waves and checks
every rule. People confirm the settings, decide the exceptions and approve the plan.

| | |
|---|---|
| **Live demo** | https://d3hoi4fhhy0eu7.cloudfront.net (Amazon Bedrock, Nova Pro). Runs need an access code; it is on our poster, or ask the team. |
| **Final submission** | Branch `main`, commit tagged `final-submission` (see [Reproducibility](#5-reproducibility)) |
| **Team** | Chaitanya Muzumdar, Dhruvik Chetankumar Asmani, Tejas Rajaram Uttare, Vraj Ashokbhai Chaudhari ([contributions](#6-team-contributions)) |
| **Reports** | [Milestone 1](docs/CSE598_Cloud_Migration_Milestone_1_Report_Group_2.pdf), [Milestone 2](docs/CSE598_Cloud_Migration_Milestone_2_Report_Group_2.pdf), [Milestone 2 results](docs/MILESTONE2_RESULTS.md), [architecture notes](docs/ARCHITECTURE.md) |

![CloMap, live on AWS](docs/images/demo-home.png)

**Contents:** [1 Problem and stakeholder needs](#1-problem-stakeholder-needs-and-deliverables) ·
[2 Agentic system](#2-the-agentic-system) · [3 Evaluation](#3-evaluation-and-results) ·
[4 Failures and limitations](#4-failure-analysis-and-limitations) · [5 Reproducibility](#5-reproducibility) ·
[6 Team contributions](#6-team-contributions) · [7 Repository layout](#7-repository-layout)

---

## 1. Problem, stakeholder needs and deliverables

**Intended users.** Cloud migration architects and consultants preparing an initial rehost assessment for AWS,
usually in a planning workshop with application owners.

**Problem.** Discovery tools export a CSV of servers: application, vCPU and RAM, utilization, OS, business tags,
storage, current monthly cost and outbound connections. Turning it into a migration plan means deriving who depends
on whom (the CSV records only outbound calls), moving dependent servers in a safe order, packing waves under a
transfer-volume limit, honoring requests to move some applications early, picking valid AWS instance sizes, and
estimating cost and risk. By hand this is days of spreadsheet work. Handing it to a language model alone fails
quietly: the stakeholder's original LLM pipeline (our baseline B0) left waves above the limit unreported and chose
Azure for an AWS migration ([Section 3](#3-evaluation-and-results)).

**Success criteria** (agreed at Milestone 1 and confirmed at the Milestone 2 meeting):

- *Hard criteria:* zero dependency-order violations; no wave above 3,000 GB unless a person approves an indivisible
  group; zero undersized or non-AWS instances; every feasible early-migration request honored; costs reconcile with
  the frozen AWS catalog.
- *Targets:* at least 85% constraint-parsing accuracy, at least 90% completion over at least 10 runs, at least 60%
  wave utilization, and a stakeholder rating of at least 4/5 for plan usefulness and explanations.

### Stakeholder engagement

We met Ananth Sundararajan Sekar on **October 2, 2026** (scoping, Milestone 1) and **November 6, 2026** (prototype
review, Milestone 2). In both meetings he said he was highly satisfied with the direction and the prototype, and in a
later online (Zoom) review he rated the finished planner **10/10 for the UI and 10/10 for correctness**. His main asks
were a chat-based web app instead of a command-line tool, and a manual way to approve a plan when an indivisible
group cannot fit under the transfer limit. The table maps each request to what we built.

| Stakeholder request (meeting) | What we delivered | Where |
|---|---|---|
| A chat-based web app instead of a command line (M1, M2) | The Constraint Agent chat turns a request into settings the user sees and confirms. A Streamlit console came first (Milestone 2); the CloMap web app is now live on AWS. | [constraint_agent.py](p1/agents/constraint_agent.py), [web/](web/), live demo |
| A manual option to approve the plan when indivisible groups exceed the limit (M2) | Human review step: approve the exception, exclude a server and re-plan, or reject the plan. Code decides which items need a person and which actions are allowed; only a plan that passes every rule can be approved, and every decision is logged. | `human_review` in [supervisor.py](p1/supervisor.py); "Run & review" tab |
| Keep migration traffic to 3,000 GB per wave (M1, M2) | Configurable per-wave limit; the validator blocks any wave over the limit that a person has not approved. | [scheduler.py](p1/core/scheduler.py), [validation.py](p1/core/validation.py) |
| Model throughput and cutover windows separately from the volume limit (M2) | Transfer-time model: link bandwidth, efficiency and an optional daily cap give each wave's transfer hours; a wave that cannot move within its cutover window is flagged with the data to pre-seed. | [transfer.py](p1/core/transfer.py), [scenarios](results/transfer_scenarios.md) |
| Derive inbound dependencies from outbound records and use them in ordering (M1) | One directed edge per recorded call; reverse adjacency and inbound degree come from the same edges and feed wave order and risk. | [graphdb.py](p1/core/graphdb.py), [graph_local.py](p1/core/graph_local.py), [risk.py](p1/core/risk.py) |
| Let users mark customers or applications to move early (M1) | Early requests from the chat or the CSV flag go to the earliest feasible wave together with their prerequisites. | [planning.py](p1/core/planning.py) |
| WCC alone is not enough for oversized components (M1) | WCC separates portfolios, SCC keeps cycles together, Louvain communities guide packing (Neo4j GDS, networkx fallback). | [graphdb.py](p1/core/graphdb.py) |
| Compare current cost with AWS cost (M1) | Static 17-SKU us-east-1 catalog; monthly cost and savings per server and wave, with the assumptions stated. | [finops.py](p1/core/finops.py), [aws_pricing_catalog.json](data/aws_pricing_catalog.json) |
| Start from what exists and keep the discovery artifacts (M1) | A data contract and a data-quality report for every run (duplicates, missing fields, unresolved connections). | [data.py](p1/core/data.py), `runs/<id>/quality_report.json` |
| Use synthetic data; real discovery and cost data are proprietary (M2) | The stakeholder's sample with synthesized fields, plus synthetic portfolios of 30 to 500 servers. | [data/](data/) |

### Final deliverables (agreed at Milestone 2)

| Deliverable | Where |
|---|---|
| A reproducible P1 web planner | CloMap web app ([web/](web/)), live on AWS, runnable locally and in Docker; Streamlit console ([app.py](app.py)) and CLI ([run_p1.py](run_p1.py)) |
| A B0 / B1 / P1 evaluation | [Section 3](#3-evaluation-and-results), [results/](results/) |
| A presentation with a screenshot walkthrough | Poster [poster/Group02_Poster.pdf](poster/Group02_Poster.pdf); screenshots of every planner step in [results/screenshots/clomap/](results/screenshots/clomap/) |

---

## 2. The agentic system

```
chat ──► Constraint Agent ──► user confirms ──► Supervisor (LangGraph state machine)
          discover → build graph (Neo4j GDS) → size & price → risk → plan waves → VALIDATE
              VALIDATE ──repairable──────► Repair Agent ──► re-price ──► VALIDATE        (max 3 rounds)
              VALIDATE ──needs a person──► review drafting ──► human review ──► VALIDATE / re-plan / stop
              VALIDATE ──passed──────────► wave & risk explainers (verified) ──► export ──► user approves
          + "Ask the plan" Q&A agent (read-only Cypher, or read-only SQL without Neo4j)
```

![CloMap architecture](docs/images/architecture.png)

*The final system. Editable source: [docs/architecture.drawio](docs/architecture.drawio); open it in draw.io
(diagrams.net). The Milestone 2 workflow figure is [results/figures/architecture.png](results/figures/architecture.png).*

**Input to output.** The input is a discovery CSV (a sample or an upload) and a plain-English request. The output is
a validated plan (`plan.csv`), verified wave and risk explanations, a validation report, a cost summary, the review
and repair logs and a full trace (`trace.jsonl`), plus a chat that answers questions about the plan.

**Design rule.** The LLM interprets intent, chooses bounded actions and explains. Deterministic tools compute graph
structure, sizes, prices, risk, waves and validation. Every LLM output is either validated by a tool before it is
used or verified against tool output before it is shown, and every agent has a rule-based fallback, so the
pipeline also runs with no LLM at all (`--no-llm`).

### Agents: when they run, what they decide, how they are checked

| Agent | Runs when | Decides | Guardrails | Effect on behavior (evidence) |
|---|---|---|---|---|
| Constraint Agent | Before planning, in the chat | Turns the request into typed settings; asks when a name is ambiguous | Tools `dataset_overview` and `find_servers` ground names in the inventory; `propose_config` validates IDs, applications, cloud and limit; nothing runs until the user confirms | 30 of 31 labeled requests correct (96.8%) |
| Repair Agent | The validator finds a repairable violation (an undersized server) | Picks a fitting AWS instance or escalates to a person | Tools `list_violations`, `get_server`, `find_instance_types`, `resize_server`, `escalate_to_human`; a resize must fit the server; at most 3 rounds, then re-validation | With repair off, 5 D1 servers stay undersized and the plan is blocked (ablation) |
| Review drafter | Items need a person (an indivisible group over the limit, missing discovery data, an escalation) | Drafts a summary and a recommended action | Code sets the allowed actions; the reviewer decides | 7 items drafted in the Bedrock D1 run |
| Risk explainer | After validation passes | Explains each server's risk factors | A verifier rejects any factor the server does not have; one retry, then a template | 45 of 45 servers with risk factors explained on the first pass (Bedrock D1 run) |
| Wave explainer | After validation passes | Explains why each wave looks the way it does | Every number and name is checked against the plan; one retry, then a template | In the Milestone 2 case study the verifier rejected a Wave 8 explanation and the retry passed |
| Ask the plan | After the plan exists | Writes a read-only query | A Cypher guard allows reads only; the agent can revise a failing query; the rows used are shown | 92.6% correct rows vs 77.8% for LangChain's GraphCypherQAChain |

The **supervisor** ([supervisor.py](p1/supervisor.py)) is a LangGraph state machine with typed per-run state, a
checkpoint after every node and an interrupt for human review. The **deterministic tools** live in [p1/core/](p1/core/):
data contract, Neo4j GDS graph store with a networkx fallback, sizing matrix and AWS catalog, FinOps, weighted risk
scoring, the scheduler, the transfer-time model, the validator, the explanation verifiers and the Cypher guard. One
model factory ([p1/llm.py](p1/llm.py)) serves every agent from ASU Voyager, OpenAI, Google Gemini or Amazon Bedrock.

**Transfer time.** The wave limit caps data volume; [transfer.py](p1/core/transfer.py) estimates how long each wave
takes to move. Throughput is link bandwidth times efficiency (by default 1 Gbps × 0.8 = 360 GB/h), optionally limited
by a daily cap, measured against a cutover window per wave (48 h by default). The validator reports every wave's
transfer hours and flags a wave that misses its window, together with the volume to pre-seed (replicate or ship)
before the window opens. The flag is a warning, so it never blocks a plan on its own. Link settings come from
`P1_LINK_MBPS`, `P1_LINK_EFFICIENCY`, `P1_DAILY_CAP_GB` and `P1_CUTOVER_HOURS`, the CLI flags or the API's run
config, and are recorded in each run's `run_log.json`. The estimates are in `wave_summary.json`,
`validation_report.json`, `explanations.md` and the plan API.

### Execution evidence: one complete run

Amazon Nova Pro on Bedrock, D1, with the request from the Milestone 2 case study: *"Keep each wave under 3 TB, move
the CRM and payment gateway apps early, and start with a small low-risk pilot wave."* Full outputs are in
[results/evidence/final/bedrock-novapro-d1/](results/evidence/final/bedrock-novapro-d1/).

```
Discovery & data quality      50 servers, 38 dependencies, 3 incomplete records
Dependency graph              19 portfolios, 3 cycles, 4 oversized
Sizing & FinOps               $37,533 -> $9,984/month
Risk scoring                  High 34, Low 13, Medium 3
Wave planning                 11 waves, 4 over-limit groups, pilot 4 servers
Validation                    9 blocking violations, 7 items for review
Repair Agent                  round 1: 5 resized, 0 escalated (llm)
Re-pricing                    $13,068/month after repair
Validation                    4 blocking violations, 7 items for review
Review drafting               7 items drafted for the reviewer
Human review                  7 decisions recorded
Validation                    0 blocking violations, 0 items for review
Explanations                  explanations verified
Status: ready_for_approval | 11 waves | 0 dependency violations | 4 over-limit waves, all approved | early on time 100%
Agents: 11 LLM calls, 13 tool calls (0 errors), 0 fallbacks, 26,360 tokens, 43.1 s
```

### Walkthrough: one run on the live site

The same request on the deployed site (2026-12-01, Amazon Nova Pro on Bedrock, D1). Click an image to see it full size.

| | |
|---|---|
| ![Constraint chat](docs/images/demo-constraints.png) | ![Agents running](docs/images/demo-run.png) |
| **1 · Describe the constraints.** The Constraint Agent turns the request into settings you can edit; nothing runs until you confirm. | **2 · The agents run.** The supervisor's progress: the deterministic steps, the validation gate, then the Repair Agent resizing 5 servers. |
| ![Human review](docs/images/demo-review.png) | ![Migration plan](docs/images/demo-plan.png) |
| **3 · You decide the exceptions.** Indivisible groups above 3,000 GB come to the reviewer. The drafter recommended rejecting them; the reviewer approved them, which is the manual approval the stakeholder asked for (see F7). | **4 · The plan.** 11 waves, every rule passed, early requests on time; red bars are approved exceptions. |
| ![Wave explanations](docs/images/demo-waves.png) | ![Dependency map](docs/images/demo-map.png) |
| **5 · Every wave explained.** Explanations are checked against the plan; cost and risk sit beside them. | **6 · Dependency map.** Columns are waves; orange links are dependencies split across waves. |
| ![Ask the plan](docs/images/demo-ask.png) | ![Audit trail](docs/images/demo-audit.png) |
| **7 · Ask the plan.** A read-only Cypher query on Neo4j and the rows behind the answer. | **8 · Audit trail.** 13 LLM calls, 14 tool calls, no fallbacks; every step is in `trace.jsonl`. |

---

## 3. Evaluation and results

### Systems, datasets and conditions

| System | Description |
|---|---|
| **B0** | The stakeholder's original six-stage LLM + Neo4j pipeline ([ananthsekar007/migration-planning-ai](https://github.com/ananthsekar007/migration-planning-ai)), run unmodified by [baselines/run_b0.py](baselines/run_b0.py). It picks a cloud, sizes servers, scores risk and uses each weakly connected component as a wave. |
| **B1** | Greedy rule-only planner ([baselines/b1_greedy_wave_agent.py](baselines/b1_greedy_wave_agent.py)): the same cleaning and cycle-safe packing as P1, but size-first order, the original sizing matrix and binary risk; no agents, priorities or repair. |
| **P1** | This system. |

| Dataset | Servers / dependencies | Source and planning challenge |
|---|---|---|
| D1 | 50 / 38 | Stakeholder sample with synthesized transfer volumes, current costs and early flags; a 45 TB cycle and incomplete records ([sample.csv](data/sample.csv)) |
| D2 | 83 / 109 | Synthetic portfolio with long chains and a 30-server data platform over the cap ([synthetic_83.csv](data/synthetic_83.csv)) |
| D3_30 | 30 / 52 | Generated portfolio: shared AD/DNS, fan-in databases, cycles, missing fields ([D3_30.csv](data/benchmark/D3_30.csv)) |
| D3_100 | 100 / 164 | Larger generated portfolio with more oversized workloads ([D3_100.csv](data/benchmark/D3_100.csv)) |

D3 portfolios were written by `gpt-oss-120b`; seeded code added topology, defects, ground truth
(`D3_*_truth.json`) and early flags. A 500-server portfolio (`D3_500.csv`, 899 dependencies) was also generated.

**Conditions.** Each portfolio is one planning task: 4 portfolios and 263 servers in total. Every plan is scored by
the same validator with the same cleaned input and a 3,000 GB per-wave limit. P1 ran 3 times per dataset (12 runs);
each baseline ran once. P1 used `qwen3-coder-30b-a3b-instruct` on ASU Voyager at temperature 0, AWS as the target,
the CSV early flags and no pilot, with a 60 s timeout and a 6,000-token output cap per call (the first two D1 runs
used 120 s and no cap). Batch runs replaced the human reviewer with a fixed policy: approve reported indivisible
groups, acknowledge data gaps. Raw rows: [results/eval_runs.json](results/eval_runs.json); tables:
[results/eval_tables.md](results/eval_tables.md); plans: [results/plans/](results/plans/).

### Planning results

*Strict pass* means every validator check passes with no exception to the 3,000 GB cap. *Over / unreported* counts
waves above the cap, then those not reported. *Under / non-AWS* counts undersized instances, then non-AWS ones.
*Split* is the share of dependencies that cross waves. *Utilization* excludes exception waves, the pilot and the
final regular wave. P1 time is the median of 3 runs (means are in [MILESTONE2_RESULTS.md](docs/MILESTONE2_RESULTS.md)).

| Data | System | Strict pass | Over / unreported | Under / non-AWS | Early on time % | Split % | Util. % | Waves | Time s |
|---|---|---|---|---|---|---|---|---|---|
| D1 | B0 | Fail | 4 / 4 | 5 / 0 | 0.0 | 0.0 | 18.3 | 19 | 129.4 |
| D1 | B1 | Fail | 4 / 0 | 5 / 0 | 25.0 | 44.7 | 99.1 | 10 | 0.02 |
| D1 | **P1** | Fail | 4 / 0 | 0 / 0 | **100.0** | 44.7 | 99.1 | 10 | 278.0 |
| D2 | B0 | Fail | 1 / 1 | 0 / 83 | 0.0 | 0.0 | 22.9 | 24 | 173.3 |
| D2 | B1 | Fail | 0 / 0 | 0 / 0 | 12.5 | 56.9 | 99.7 | 13 | 0.02 |
| D2 | **P1** | **Pass** | 0 / 0 | 0 / 0 | **100.0** | 50.5 | 98.4 | 13 | 300.8 |
| D3_30 | B0 | Fail | 1 / 1 | 0 / 30 | 0.0 | 0.0 | n/a | 2 | 151.0 |
| D3_30 | B1 | Fail | 0 / 0 | 7 / 0 | 0.0 | 59.6 | 84.4 | 8 | 0.05 |
| D3_30 | **P1** | **Pass** | 0 / 0 | 0 / 0 | **100.0** | 57.7 | 73.9 | 9 | 78.1 |
| D3_100 | B0 | Fail | 2 / 2 | 0 / 100 | 0.0 | 0.0 | 12.4 | 11 | 172.3 |
| D3_100 | B1 | Fail | 6 / 0 | 21 / 0 | 16.7 | 72.6 | 97.1 | 21 | 0.02 |
| D3_100 | **P1** | Fail | 6 / 0 | 0 / 0 | **100.0** | 68.3 | 83.6 | 23 | 324.0 |

All 12 plans had zero dependency-order violations. Under the strict cap P1 passed D2 and D3_30; its only blockers
on D1 and D3_100 were indivisible groups that alone exceed 3,000 GB. Under a common exception rule for all systems
(a wave holding exactly one such group may exceed the cap if it is reported), **P1 passed 4 of 4 portfolios, B0 and
B1 0 of 4**. P1 run times ranged from 76.9 to 492.6 s (D1 152.5–492.6, D2 204.1–321.4, D3_30 76.9–82.2,
D3_100 215.0–359.5).

![Main results](results/figures/main_results.png)

**Where P1 improves.** It is the only system that met every hard criterion. It placed all feasible early requests on
time, while B1, which ignores the flag, managed 0 to 25% and B0 has no early handling. The Repair Agent fixed every
server the sizing matrix made too small (5 on D1, 7 on D3_30, 21 on D3_100), which B1 left undersized. P1 also split
fewer dependencies than B1 on D2 (50.5% vs 56.9%), D3_30 (57.7% vs 59.6%) and D3_100 (68.3% vs 72.6%) and tied on
D1, the effect of its community-aware priority.

**Where results are comparable.** P1 and B1 both had zero dependency violations, both reported every indivisible
group above 3,000 GB, and both stayed above the 60% utilization target.

**Where P1 underperforms.** It filled waves less fully than B1 on D2 (98.4% vs 99.7%), D3_30 (73.9% vs 84.4%) and
D3_100 (83.6% vs 97.1%), because it places early requests and keeps dependent servers together before filling
capacity. It also takes minutes and dozens of model calls per run where B1 takes milliseconds. B0's 0% split is not a
strength: it puts each connected component in one wave regardless of size, which leaves unreported waves above
3,000 GB and 12 to 23% utilization. B0 also chose Azure instead of AWS on D2, D3_30 and D3_100 and wrote no risk
labels there.

### Agent-level results

| Benchmark | Result | Target |
|---|---|---|
| Constraint parsing: 31 labeled requests (text by `gpt-oss-120b`, labels by code) | 30/31 correct (96.8%): 24/24 clear requests exact, a clarifying question on 6 of 7 ambiguous requests, no unnecessary questions | ≥ 85% |
| Ask the plan: 27 questions on D1 | P1: 25/27 correct row sets (92.6%), 21/27 correct answers, 0 query errors, 2.9 s mean. B0-style GraphCypherQAChain: 21/27 (77.8%), 16/27, 2 errors, 4.1 s | — |
| Completion reliability | 12/12 P1 runs completed with valid plans and matching wave assignments within each dataset | ≥ 90% over ≥ 10 runs |
| Guardrails over the 12 runs | 145 model calls, 244 tool calls, 0 tool errors, 18 explanations rejected by verifiers before they were shown | — |

Details: [constraint scores](results/constraint_eval_qwen3-coder-30b-a3b-instruct.json),
[Q&A scores](results/qa_eval_qwen3-coder-30b-a3b-instruct.json).

### Ablations (D1 / D2)

| Variant | What changes | Waves | Split deps % | Undersized | Mean time s |
|---|---|---|---|---|---|
| P1 | Full system | 10 / 13 | 44.7 / 50.5 | 0 / 0 | 292 |
| P1-rules | Every LLM step replaced by its rule fallback | 10 / 13 | 44.7 / 50.5 | 0 / 0 | 0.5 |
| P1-norepair | Repair Agent off | 10 / 13 | 44.7 / 50.5 | 5 / 0 | 91 |
| P1-strict | Prototype packing (no same-wave dependencies) | 11 / 33 | 78.9 / 100 | 0 / 0 | 55 |
| P1-qwen3-235b-a22b | Larger agent model (D1 only) | 10 | 44.7 | 0 | 1264 |
| B1-strict | B1 with prototype packing | 11 / 33 | 78.9 / 100 | 5 / 0 | < 0.1 |

The rule-only variant produces the same plan structure, so plan quality comes from the deterministic tools, as the
stakeholder's design intended. The agents add the decisions around the plan: understanding the request, repairing
sizes (without repair the plan is blocked), drafting review options, explaining waves with checked numbers and
answering questions. The larger model produced the same D1 plan four times slower, so we kept the smaller one.

### Transfer-time scenarios

Each dataset was planned by P1 under four link scenarios: rule-only mode, the 3,000 GB limit and 80% link
efficiency. Sources: the [full table](results/transfer_scenarios.md) and [raw rows](results/transfer_scenarios.json),
generated by `python eval/transfer_scenarios.py`.

| Dataset | Scenario | Waves | Waves that miss the window | Longest wave | Pre-seed GB |
|---|---|---|---|---|---|
| D1 | 1 Gbps, 48 h window | 10 | 1 (wave 2, the 45 TB warehouse) | 125.0 h | 27,720 |
| D1 | 10 Gbps, 48 h window | 10 | none | 12.5 h | 0 |
| D1 | 1 Gbps, 2 TB/day cap, 48 h window | 10 | 3 (waves 2, 8, 9) | 530.8 h | 43,000 |
| D1 | 500 Mbps, 12 h overnight window | 10 | 9 of 10 | 250.0 h | 54,420 |
| D2 | 1 Gbps, 48 h window | 13 | none | 8.3 h | 0 |
| D3_100 | 1 Gbps, 2 TB/day cap, 48 h window | 22 | 6 of 22 | 96.5 h | 13,636 |
| D3_500 | 1 Gbps, 48 h window | 78 | none | 24.5 h | 0 |
| D3_500 | 1 Gbps, 2 TB/day cap, 48 h window | 78 | 19 of 78 | 98.3 h | 41,656 |

On a 1 Gbps link a regular 3,000 GB wave moves in about 8 hours, so the volume limit shapes the waves, not the link.
Only D1's approved 45 TB warehouse group misses a 48 h window: about 27.7 TB must be pre-seeded, or the link raised
to 10 Gbps. A daily cap or a short overnight window changes the picture quickly. That is why the model reports
pre-seed volumes rather than only a yes/no.

### Final-phase runs (after Milestone 2)

| Run | Result | Evidence |
|---|---|---|
| Cost after excluding servers: Milestone 2 case replayed through the web API (2026-12-01) | Before the fix the summary reported $13,067.63 against $12,763.95 in the active rows. After the fix both are $12,763.95 ($36,727.50 current), locally and on the live site | [before](results/evidence/final/cost_after_exclusion_before_fix.json), [after, local](results/evidence/final/cost_after_exclusion_after_fix_local.json), [after, live](results/evidence/final/cost_after_exclusion_after_fix_live.json) |
| Transfer-time scenarios | 16 planning runs on D1, D2, D3_100 and D3_500 | [transfer_scenarios.md](results/transfer_scenarios.md) |
| D1 with Amazon Nova Pro on Bedrock (2026-11-22) | Valid plan in 43.1 s; 11 LLM calls, 26,360 tokens, 0 fallbacks | [bedrock-novapro-d1/](results/evidence/final/bedrock-novapro-d1/) |
| D1 with Amazon Nova 2 Lite on Bedrock (2026-11-22) | Same plan in 26.5 s; 16 LLM calls, 41,720 tokens, 0 fallbacks | [bedrock-nova2lite-d1/](results/evidence/final/bedrock-nova2lite-d1/) |
| D1 with Claude Haiku 4.5 on Bedrock | Refused by Bedrock (failure F5) | [log](results/evidence/final/bedrock-claude-haiku-d1.log) |
| Live site, browser end-to-end (2026-12-01, after the final deploy) | Inventory → chat → run → review → plan → map → ask → audit with no page or console errors; the same test passes locally on desktop and mobile | [walkthrough](#walkthrough-one-run-on-the-live-site), [screenshots](results/screenshots/clomap/), [scripts/e2e_ui.py](scripts/e2e_ui.py) |
| Unit and API tests | 73 passed, including 8 for the transfer model and the cost totals | [tests/](tests/), [test_transfer_and_costs.py](tests/test_transfer_and_costs.py) |

The team also ran D3_500 and further repeated trials locally; those outputs are not committed, so the tables above
report the committed Milestone 2 runs.

### Success criteria

| Criterion | Target | Result | Met |
|---|---|---|---|
| Dependency-order violations | 0 | 0 on all 4 portfolios | Yes |
| Waves over 3,000 GB | None unless a person approves | 0 unreported; every over-limit wave holds one indivisible group, reported for approval | Yes |
| Undersized or non-AWS instances | 0 | 0 | Yes |
| Feasible early requests on time | 100% | 100% on all 4 | Yes |
| Costs reconcile with the catalog | Exact | Every server's price is checked against the catalog, and the validator checks that the summary equals the active plan rows, including after an exclusion (F4, fixed) | Yes |
| Transfer time per wave (Milestone 2 follow-up) | Estimated; waves that miss their window flagged | Every wave's hours and pre-seed volume reported; scenarios on 4 datasets | Yes |
| Constraint parsing | ≥ 85% | 96.8% | Yes |
| Completion reliability | ≥ 90% over ≥ 10 runs | 12/12 | Yes |
| Wave utilization | ≥ 60% | 73.9 to 99.1% | Yes |
| Stakeholder rating | ≥ 4/5 for usefulness and explanations | 10/10 for the UI and 10/10 for correctness, in an online (Zoom) review | Yes |

---

## 4. Failure analysis and limitations

Each case separates what we observed (with the evidence) from what we suspect caused it.

**F1. The prototype Risk Agent labeled servers it could not see.** *Observed:* in the prototype run on D1, the
LLM-written Cypher returned OS and tags but no server IDs, yet the model wrote High/Low labels for SRV-001 to SRV-040;
22 of 40 disagreed with the stakeholder's rule, and SRV-004 (Windows Server 2008, PCI-DSS) was labeled Low. On D2 it
sent labels for IDs that do not exist, and the tool reported 15 updates
([results/evidence/prototype_v0/](results/evidence/prototype_v0/README.md)). *Suspected cause:* when a tool's input
is missing, the model completes the pattern from its prompt instead of stopping. *Fix:* P1 computes risk in code;
the model only explains factors it is given, a verifier rejects any factor the server lacks, then one retry, then a
template. A unit test checks that every server the stakeholder's rule marks High stays High.

**F2. The LLM endpoint stalled mid-run (partial success).** *Observed:* in run D1/P1 repeat 2, one wave-explanation
request got no answer for 362 s (three 120 s attempts) while new requests answered in under a second. The explainer
fell back to a template and the plan stayed valid, but the run took 492.6 s instead of about 150 s
([eval_runs.json](results/eval_runs.json), [MILESTONE2_RESULTS.md](docs/MILESTONE2_RESULTS.md) §5.2). *Suspected
cause:* a runaway generation on the shared endpoint with no output limit. *Fix:* a 60 s timeout per attempt and a
6,000-token output cap; afterwards the 95th-percentile call took 34.1 s.

**F3. The Constraint Agent guessed instead of asking.** *Observed:* "Create a migration plan with a wave limit of
3000 GB, moving ERP early" matches ERP_System and ERP_Dev in D1. The labeled answer is a clarifying question, but the
agent proposed both; it was the only miss of 31 (case `D1-ambiguous-01` in the
[constraint scores](results/constraint_eval_qwen3-coder-30b-a3b-instruct.json)). *Suspected cause:* the prompt says
to ask when a name matches several unrelated applications, and the model treated production and development copies
as related. *Next step:* a code check in `propose_config` that flags any name expanding to more than one application.

**F4. The cost summary was not refreshed after a server was excluded (fixed).** *Observed:* Milestone 2 found the
cost summary out of step with the plan, and we replayed the case through the web API on 2026-12-01 before fixing it.
After SRV-014, SRV-031 and SRV-032 were excluded at review, the plan re-validated with 47 servers and 11 waves. The
summary still reported $13,067.63 per month while the active rows totalled $12,763.95; the $303.68 difference is
exactly the three excluded servers ([before](results/evidence/final/cost_after_exclusion_before_fix.json)).
*Cause:* the totals were computed only in `size_and_price` and `reprice`, over every server. An exclusion routes
`human_review` to `plan_waves` and `validate`, so the summary, dashboard and export kept the earlier totals. The
validator checked only per-row prices, so the plan still passed.
*Fix:*
- `finops.summarize` totals only the servers still in the plan, and `plan_waves` re-totals whenever the plan changes.
- The validator now blocks any plan whose summary differs from its active rows (`COST_SUMMARY`).

*Check:* a new test excludes the same three servers and checks that the summary, `finops_summary.json` and the active
rows of `plan.csv` agree. The replay now reports $12,763.95 in both the summary and the rows, locally
([after](results/evidence/final/cost_after_exclusion_after_fix_local.json)) and on the live site
([after, live](results/evidence/final/cost_after_exclusion_after_fix_live.json)).

**F5. Claude models on Bedrock were refused (final phase).** *Observed:* a D1 run with
`bedrock:us.anthropic.claude-haiku-4-5-20251001-v1:0` failed at the Constraint Agent's first call with
`ResourceNotFoundException: Model use case details have not been submitted for this account`
([log](results/evidence/final/bedrock-claude-haiku-d1.log)). *Cause:* an account-level requirement (Anthropic's
use-case form), not our code, but the run stopped instead of degrading. *Fix:* Amazon Nova Pro became the default,
a server-side allow-list (`P1_BLOCKED_MODELS`) hides models the account cannot call, and the CLI falls back to the
CSV flags when the Constraint Agent errors. Nova Pro and Nova 2 Lite then completed D1 with 0 fallbacks.

**F6. A redeploy collided with a replaced server (final phase, operations).** *Observed:* on 2026-12-01 a stack
update replaced the EC2 instance because CloudFormation re-resolved the "latest Amazon Linux" image parameter. Our
code rollout reached the new server while its first-boot setup was still installing Docker; `dnf` failed, the
rollout stopped, and the site returned HTTP 504 for a few minutes
([log](results/evidence/final/deploy_2026-12-01_redeploy_failed.log)). *Fix:* updates now pin the running server's
image, and the rollout waits for first boot to finish (`cloud-init status --wait`). The re-run updated in place
([log](results/evidence/final/deploy_2026-12-01_redeploy_fixed.log)); the URL and access code did not change.

**F7. The Review drafter recommends rejecting exceptions the policy approves (partial success).** *Observed:* in the
live and local runs of 2026-12-01, the Review drafter on Amazon Nova Pro recommended `reject_plan` for every
indivisible over-limit group, including the 45 TB warehouse ([live](docs/images/demo-review.png),
[local](results/screenshots/clomap/03_review.png)). Under the team's policy these groups are approved with a pre-seed
plan, so the reviewer overrode each recommendation. *Suspected cause:* the drafter is told that a group exceeds the
limit, but not the policy for indivisible groups or the transfer-time estimate, so it picks the most cautious action.
*Why it is contained:* recommendations are advisory; code fixes the allowed actions and the reviewer decides.
*Next step:* give the drafter the exception policy and the transfer-time estimate, and measure how often reviewers
agree with it.

### Limitations

- **Transfer time is a first-order model.** `Transfer_GB` (default: `Storage_GB`) stands in for migration traffic,
  moved at a constant throughput over one link with an optional daily cap. Replication, delta syncs, compression and
  a calendar of different windows per wave are not modelled. The model flags waves that miss their window but does
  not yet re-pack them.
- **Costs are estimates.** Current costs in D1 to D3 are synthesized with a documented formula. AWS prices are a static
  us-east-1 Linux On-Demand snapshot for compute only (no storage, data transfer, support, or Windows/SQL Server
  licences, which are flagged per server), so savings percentages are illustrative.
- **Model coverage.** Agent accuracy was benchmarked with `qwen3-coder-30b` (Milestone 2). The live app runs Amazon
  Nova Pro, which produced the same D1 plan, but the constraint and Q&A benchmarks were not re-run on it.
- **Dependency direction.** An edge A → B ("A calls B") requires wave(A) ≤ wave(B), with the same wave allowed.
- **Operations.** Runs and chats live in server memory and expire after three hours; Neo4j holds one plan at a time,
  so runs are serialized; the public demo uses a shared access code, not user accounts; one region, one instance.

More detail: [Limitations.md](Limitations.md).

**Next steps:** add the F3 check; give the Review drafter the exception policy (F7); let the scheduler use transfer
time when it packs waves, with a window calendar per wave; re-run the agent benchmarks on Bedrock models; persist
runs; add regional and licence-aware pricing.

---

## 5. Reproducibility

**Final code:** branch `main`, the commit tagged `final-submission`. Tejas reproduced the full setup from a clean
checkout before submission.

### Requirements

- Python 3.10 or newer (3.11 and 3.13 tested). Exact versions: [requirements.txt](requirements.txt) (everything) and
  [requirements-web.txt](requirements-web.txt) (the web app container).
- Optional: Docker with Compose v2 for Neo4j 5 + GDS + APOC. Without it the graph stage uses networkx and Ask the plan
  uses read-only SQL over an in-memory SQLite copy of the plan.
- Optional: credentials for one LLM provider. Without them every agent uses its rule fallback (`--no-llm`).

### Install and configure

```bash
cp .env.example .env          # pick P1_LLM_PROVIDER and set its key(s); never commit .env
python3.11 -m venv venv && source venv/bin/activate       # Windows: .\start.ps1 does all of this
pip install -r requirements.txt
docker compose up -d          # optional: Neo4j on ports 7475 (browser) / 7688 (bolt)
```

| Provider | `P1_LLM_PROVIDER` | Credentials | Default model |
|---|---|---|---|
| ASU Voyager (OpenAI-compatible) | `asu` | `ASU_RC_API_KEY` (ASU Wi-Fi or VPN) | `qwen3-coder-30b-a3b-instruct` |
| OpenAI (or any OpenAI-compatible URL) | `openai` | `OPENAI_API_KEY` (+ optional `OPENAI_BASE_URL`) | `gpt-4.1-mini` |
| Google Gemini | `gemini` | `GOOGLE_API_KEY` (or `GEMINI_API_KEY`) | `gemini-2.5-flash` |
| Amazon Bedrock (Converse) | `bedrock` | `AWS_ACCESS_KEY_ID` + `AWS_SECRET_ACCESS_KEY`, or `AWS_BEARER_TOKEN_BEDROCK`, or `AWS_PROFILE`; `AWS_REGION` | `us.amazon.nova-pro-v1:0` |

Pick the model in `.env`, on the CLI (`--provider`, or `--model provider:model`), or in the web app, which lists the
models the server has credentials for. Keys typed into the Streamlit console's sidebar stay in that session's memory
and are never written to disk, logs or run files.

### Run

```bash
uvicorn web.server:app --port 8000          # CloMap web app at http://localhost:8000 (Windows: .\start.ps1 -Web)
streamlit run app.py                         # Milestone 2 Streamlit console at http://localhost:8501

# CLI: request -> Constraint Agent -> confirmation -> plan (--yes auto-confirms and uses the batch review policy)
python run_p1.py --dataset data/sample.csv \
  --request "Keep each wave under 3 TB, move the CRM and payment gateway apps early, and start with a small low-risk pilot wave" --yes
python run_p1.py --dataset data/sample.csv --interactive        # answer the agent's questions and decide review items
python run_p1.py --dataset data/sample.csv --yes --no-llm --no-neo4j   # offline, rule-only
python run_p1.py --dataset data/sample.csv --yes --no-llm --link-mbps 1000 --daily-cap-gb 2000 --cutover-hours 48
                                                                # transfer-time settings (also --link-efficiency)
python run_p1.py --check-llm --provider bedrock                 # test a provider: chat, tool calling, structured output

docker compose up -d --build                 # web app + Neo4j in Docker
```

Each run writes `runs/<run_id>/`: `plan.csv`, `wave_summary.json` (with verified explanations),
`validation_report.json`, `graph_summary.json`, `finops_summary.json`, `quality_report.json`, `review_log.json`,
`repair_log.json`, `explanations.md`, `run_log.json` (config, model, prompt, catalog and lifecycle versions, timings,
metrics) and `trace.jsonl` (every node, LLM call, tool call, verification and fallback).

### Test and evaluate

```bash
python -m pytest -q tests                                   # 73 tests: core, agents (offline), transfer, providers, web API
python scripts/smoke_api.py                                 # API end to end: chat -> run -> review -> plan -> ask -> trace
python scripts/e2e_ui.py [--mobile] [--base URL --code CODE]   # browser end to end with screenshots per step

python data/benchmark/generate_benchmark.py                 # rebuild D3 from the cached gpt-oss-120b output
python eval/run_eval.py --datasets D1,D2,D3_30,D3_100 --p1-repeats 3 \
       --ablation-datasets D1,D2 --b0-repo ../migration-planning-ai      # the Milestone 2 planning results
python eval/eval_constraints.py                             # constraint parsing (31 labeled requests)
python eval/eval_qa.py                                      # Ask the plan vs GraphCypherQAChain
python eval/make_figures.py                                 # results/figures/*.png
python eval/transfer_scenarios.py                           # transfer-time scenarios (rule-only, a few seconds)
```

B0 runs unmodified from a local clone of the stakeholder repository: `baselines/run_b0.py` swaps in the input file,
runs `./run_pipeline.sh --clean --run` and restores the original file. Without the clone, B0 is skipped; its saved
plans and logs are in [results/plans/](results/plans/).

### Deploy to AWS

```bash
python deploy/aws_deploy.py          # create or update in place; prints the HTTPS URL, access code and share link
python deploy/aws_deploy.py --status
python deploy/aws_teardown.py        # delete everything (stops all charges)
```

[deploy/cloudformation.yml](deploy/cloudformation.yml) creates one stack: a CloudFront distribution (HTTPS, security
headers, no caching) in front of a t3.medium EC2 instance that runs the app and Neo4j in Docker
([server_setup.sh](deploy/server_setup.sh)). The instance calls Bedrock through its IAM role (no keys on the
server), reads secrets from SSM Parameter Store, accepts HTTP only from CloudFront with a secret origin header, uses
IMDSv2 and an encrypted disk, and is managed with Session Manager (no SSH). Updates upload a new code bundle and roll
it out with SSM Run Command, keeping the server, its image, the URL and the access code. The public demo adds an
access code (`P1_ACCESS_CODE`, also accepted as `?code=`), per-client rate limits, upload size and row limits, a cap
on concurrent runs, a model allow-list (`P1_BLOCKED_MODELS`), runs isolated by random IDs, and HTML escaping of every
model and CSV string. Cost: about $1 to $1.5 a day plus Bedrock tokens (one Nova Pro run is about 30k tokens, about
$0.03).

### Representative outputs

| Path | Contents |
|---|---|
| [results/eval_runs.json](results/eval_runs.json), [results/eval_summary.json](results/eval_summary.json), [results/eval_tables.md](results/eval_tables.md) | Every Milestone 2 planning run and the tables above |
| [results/plans/](results/plans/) | The plan each system produced on each dataset, and the B0 logs |
| [results/transfer_scenarios.md](results/transfer_scenarios.md), [.json](results/transfer_scenarios.json) | Transfer hours per wave under four link scenarios on D1, D2, D3_100 and D3_500 |
| [results/logs/](results/logs/) | Evaluation logs |
| [results/figures/](results/figures/) | Architecture and results figures |
| [results/evidence/](results/evidence/) | Prototype failure evidence and the final-phase run records ([index](results/evidence/final/README.md)) |
| [results/screenshots/clomap/](results/screenshots/clomap/) | Every step of the web app, desktop and mobile |
| [docs/images/](docs/images/), [docs/architecture.drawio](docs/architecture.drawio) | The architecture diagram (PNG and draw.io source) and the walkthrough screenshots from the live site |

### External code, models and services

- **Baseline code:** the stakeholder's pipeline [ananthsekar007/migration-planning-ai](https://github.com/ananthsekar007/migration-planning-ai), used unmodified as B0.
- **Libraries:** LangGraph and LangChain (with `langchain-openai`, `langchain-google-genai`, `langchain-aws`), pandas,
  Pydantic, networkx, the Neo4j Python driver, FastAPI, Uvicorn, Streamlit, Altair, matplotlib, boto3, pytest and
  Playwright; versions in [requirements.txt](requirements.txt).
- **Graph database:** Neo4j 5 with the Graph Data Science and APOC plugins (public Docker image, pinned in [compose.yml](compose.yml)).
- **Models:** `qwen3-coder-30b-a3b-instruct` and `qwen3-235b-a22b` on ASU Voyager (evaluation), `gpt-oss-120b`
  (D3 portfolio text and benchmark prompts), Amazon Nova Pro and Nova 2 Lite on Bedrock (live app); OpenAI and
  Google Gemini models are supported but optional.
- **Services:** ASU Voyager, Amazon Bedrock, CloudFront, EC2, S3, SSM, CloudFormation.
- **Assets:** stock photos from Pexels and Unsplash under their licences ([credits](web/static/assets/photos/CREDITS.md));
  fonts from Google Fonts.

---

## 6. Team contributions

The project was built in three stages, and the team refers to them as its first, second and third baselines. This
README calls them Stages 1 to 3, because "baseline" here means the evaluation baselines B0 and B1.

| Stage | What it is | Lead | Commits |
|---|---|---|---|
| Stage 1 | First working P1 prototype and the B1 greedy baseline | Tejas | [d8ef245](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/d8ef245a43cbdecc1a3c5e05d4a5012bb3068261), [8e22cf4](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/8e22cf4d26dbf917ce76e7cca78fe14a83a7fef4) |
| Stage 2 | The agentic backend the system still runs on, the Streamlit UI and the Milestone 2 evaluation; in the final phase, the cost-total fix and the transfer-time model | Vraj | [e68e8d1](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/e68e8d189c4ea0a90d504046ecd7f5ee9b8c901c), and the cost and transfer-time changes in the final submission |
| Stage 3 | Web app and UI, multi-provider LLM support, AWS deployment and bug fixes | Chaitanya | [aa7e93f](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/aa7e93fe0087cb3ae3746c02eb390fa83187398c), [57827fb](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/57827fbbb6f7a6b463be921839acdd584f790f79), `final-submission` |
| Throughout | Architecture, synthetic data, stakeholder communication, reports | Dhruvik | [bed9c40](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/bed9c40935ca7881d06db6cf842450a64bcc6817) and work pushed by teammates (below) |

### Dhruvik Chetankumar Asmani (Dhruvik07)

- **Architecture.** Led the project architecture: a supervisor over specialized agents and deterministic tools, a
  validation gate and a human-review queue ([Milestone 1 report](docs/CSE598_Cloud_Migration_Milestone_1_Report_Group_2.pdf),
  Figure 1), designed together with Chaitanya.
- **Synthetic data.** Produced the D1 stakeholder sample (synthesized transfer volumes, current costs and early flags
  on the stakeholder's 50-server inventory, [make_stakeholder_sample.py](data/make_stakeholder_sample.py)) and the D2
  synthetic portfolio ([generate_synthetic_data.py](data/generate_synthetic_data.py), [synthetic_83.csv](data/synthetic_83.csv)),
  and specified the synthetic benchmark tiers and the planning challenges they must contain (Milestone 1, Section 6).
  Tejas pushed these files in [d8ef245](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/d8ef245a43cbdecc1a3c5e05d4a5012bb3068261).
- **Stakeholder.** Verified the architecture and the synthetic data with Ananth Sekar and contributed to the
  constraint and evaluation design.
- **Reports.** Drafted and revised the Milestone 2 report and added it to the repository
  ([bed9c40](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/bed9c40935ca7881d06db6cf842450a64bcc6817));
  both milestone reports are in [docs/](docs/).

### Tejas Rajaram Uttare (Pegasus1106)

- **Stage 1 prototype** ([d8ef245](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/d8ef245a43cbdecc1a3c5e05d4a5012bb3068261),
  28 files): built the first end-to-end P1 pipeline on top of the stakeholder's six stages. It covers data
  normalization, the Neo4j dependency graph with inbound derivation and WCC/SCC/community grouping, sizing and cloud
  selection, the FinOps agent with the first AWS price catalog, risk scoring, a transfer-limited wave planner, a
  chat-style constraint agent, the validator and supervisor, the **B1 greedy baseline**
  (`baselines/b1_greedy_wave_agent.py`), a comparison script, the one-command runner (`run_pipeline_p1.sh`), the Neo4j
  compose file, the README and `Limitations.md`. These scripts were later replaced by `p1/` and remain in git history.
- **Repository.** Created and maintains the GitHub repository, fixed the setup instructions
  ([8e22cf4](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/8e22cf4d26dbf917ce76e7cca78fe14a83a7fef4)),
  pushed the work he shared with Dhruvik, and reproduced the full setup from a clean checkout before the final
  submission.

### Vraj Ashokbhai Chaudhari (vr978)

- **Stage 2 agentic backend** ([e68e8d1](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/e68e8d189c4ea0a90d504046ecd7f5ee9b8c901c)):
  rebuilt the prototype as the [p1/](p1/) package that the web app and the live demo still run on. It includes:
  - the LangGraph supervisor with typed state, checkpoints and the human-review interrupt;
  - the Constraint, Repair, Review-drafting, Risk-explainer, Wave-explainer and Q&A agents;
  - the deterministic core: data contract, Neo4j GDS store with networkx fallback, catalog and sizing, FinOps, risk,
    scheduler, P1 and B1 planning policies, validator, verifiers, Cypher guard;
  - export and tracing.
- **Interfaces:** the Streamlit console ([app.py](app.py)) and the CLI ([run_p1.py](run_p1.py)).
- **Evaluation:**
  - the harness ([eval/](eval/)), the B0 runner ([run_b0.py](baselines/run_b0.py)) and the revised B1;
  - the D3 generator ([generate_benchmark.py](data/benchmark/generate_benchmark.py)), which produced D3_30/100/500,
    their ground truth and the labeled constraint and Q&A test sets;
  - the test suite, [ARCHITECTURE.md](docs/ARCHITECTURE.md) and [MILESTONE2_RESULTS.md](docs/MILESTONE2_RESULTS.md).
  - He ran the Milestone 2 evaluation and prepared its results and screenshots ([results/](results/)).
- **Final phase:** completed his two Milestone 2 follow-ups.
  - **Cost totals after an exclusion (failure F4):** totals are now recomputed over the servers still in the plan, and
    a validator check blocks any plan whose summary differs from its rows
    ([finops.py](p1/core/finops.py), [validation.py](p1/core/validation.py), [supervisor.py](p1/supervisor.py)).
  - **Transfer-time model** ([transfer.py](p1/core/transfer.py)): per-wave transfer hours from link bandwidth,
    efficiency and an optional daily cap; cutover-window warnings with pre-seed volumes; CLI flags and plan-API fields.
  - **Evidence:** the worked [scenarios](results/transfer_scenarios.md)
    ([transfer_scenarios.py](eval/transfer_scenarios.py)), the [tests](tests/test_transfer_and_costs.py) and the
    before/after replays in [results/evidence/final/](results/evidence/final/README.md).

### Chaitanya Muzumdar (0xmzmdr)

- **Design.** Co-designed the architecture with Dhruvik, including the validation approach: checks for dependency
  order, transfer volume, sizing and risk completeness. Updated the prototype README
  ([aa7e93f](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/aa7e93fe0087cb3ae3746c02eb390fa83187398c)).
- **Stage 3** ([57827fb](https://github.com/Pegasus1106/cloud-migration-ai-agent-pipeline/commit/57827fbbb6f7a6b463be921839acdd584f790f79)):
  - **LLM providers:** a multi-provider layer ([p1/llm.py](p1/llm.py)) adding Amazon Bedrock, OpenAI and Google
    Gemini to ASU Voyager, with `provider:model` specs and per-session keys.
  - **Web app:** the FastAPI REST API and web app ([web/server.py](web/server.py), [web/static/](web/static/)) with
    the public-demo safeguards.
  - **Deployment:** the AWS deployment ([deploy/](deploy/)), the Docker image and compose setup, and a read-only SQL
    fallback for Ask the plan without Neo4j ([sqlstore.py](p1/core/sqlstore.py)).
  - **Bug fixes:**
    - a Windows file lock replacing `fcntl` in [graphdb.py](p1/core/graphdb.py), and UTF-8 file I/O;
    - Gemini and Bedrock content blocks in the agents and the tracer;
    - provider-aware LLM checks in the supervisor;
    - the Constraint Agent outage fallback and the model allow-list (failure F5).
  - **Tests and posters:** API and provider tests ([test_web_api.py](tests/test_web_api.py),
    [test_llm_providers.py](tests/test_llm_providers.py)), the API smoke test and browser end-to-end test
    ([scripts/](scripts/)), and the posters ([poster/](poster/)).
- **Final submission** (`final-submission`):
  - the CloMap UI ([web/static/](web/static/)) and the deployment fix for failure F6;
  - the final-phase evidence ([results/evidence/final/](results/evidence/final/README.md)), the web screenshots and
    this README.

**Work not fully reflected in commits:** the stakeholder meetings (October 2 and November 6, 2026) and the online
stakeholder rating; Dhruvik's dataset design and verification with the stakeholder; Tejas's clean-checkout
reproduction; and the team's additional local evaluation runs.

---

## 7. Repository layout

| Path | Contents |
|---|---|
| `p1/core/` | Deterministic tools: data contract (`data.py`), Neo4j/GDS store (`graphdb.py`), networkx fallback, catalog and sizing, FinOps, risk scoring, scheduler, planning policies (P1 and B1), transfer-time model (`transfer.py`), validator, verifiers, Cypher guard, SQLite Q&A store |
| `p1/agents/` | Constraint, Repair, Review-drafting, Risk-explainer, Wave-explainer and Q&A agents |
| `p1/supervisor.py`, `p1/llm.py` | LangGraph state machine (routing, human-review interrupt, auto-review policy); multi-provider model factory |
| `p1/export.py`, `p1/tracing.py`, `p1/state.py` | Outputs, audit trail, typed config and state |
| `web/server.py`, `web/static/` | REST API (OpenAPI docs at `/api/docs`) and the CloMap single-page app; `web/archive/` keeps the previous UI, not served |
| `app.py`, `run_p1.py`, `run_pipeline_p1.sh`, `start.ps1` | Streamlit console, CLI, one-command runners |
| `baselines/` | `b1_greedy_wave_agent.py` (B1), `run_b0.py` (runs the stakeholder repository unmodified) |
| `eval/` | Evaluation harness, agent benchmarks, figures, transfer-time scenarios |
| `data/` | Datasets, AWS catalog, OS lifecycle table, dataset generators |
| `tests/` | pytest suite: data contract, inbound derivation, scheduling, FinOps arithmetic, risk, validator, agent guardrails, interrupt/resume, providers, web API |
| `scripts/` | API smoke test, browser end-to-end test, web asset builder |
| `deploy/` | CloudFormation template, deploy and teardown scripts, server setup |
| `results/` | Evaluation outputs, plans, figures, evidence, screenshots |
| `poster/` | Final poster (`Group02_Poster.pdf`) and earlier versions with their build scripts |
| `docs/` | Milestone reports, Milestone 2 results, architecture notes, the architecture diagram (`architecture.drawio`) and README images (`images/`) |

The Stage 1 prototype scripts (`*_agent.py`, `supervisor.py`, `graph_utils.py`) were replaced by `p1/`; they remain
in git history at commit `d8ef245`.
