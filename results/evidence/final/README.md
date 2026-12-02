# Final-phase execution records

Runs and incidents after Milestone 2, copied from the local `runs/` folder (which is gitignored) and from deployment
logs. Absolute local paths and the AWS account id are removed; nothing else is edited.

| Path | What it shows |
|---|---|
| `bedrock-novapro-d1/` | Full P1 run on D1 with Amazon Nova Pro on Bedrock (2026-11-22), using the Milestone 2 case-study request: "Keep each wave under 3 TB, move the CRM and payment gateway apps early, and start with a small low-risk pilot wave". 43.1 s, 11 LLM calls, 13 tool calls, 0 errors, 0 fallbacks, 26,360 tokens; validated plan with 11 waves. Contains every run output (`plan.csv`, `validation_report.json`, `wave_summary.json`, `explanations.md`, `repair_log.json`, `review_log.json`, `finops_summary.json`, `graph_summary.json`, `quality_report.json`, `run_log.json`, `trace.jsonl`) and the console output (`console.log`). |
| `bedrock-nova2lite-d1/` | The same request with Amazon Nova 2 Lite: the same plan in 26.5 s with 16 LLM calls and 41,720 tokens (`run_log.json`, `validation_report.json`, `console.log`). |
| `bedrock-claude-haiku-d1.log` | The same request with Claude Haiku 4.5 on Bedrock: the first Constraint Agent call was refused because the AWS account had not submitted Anthropic's use-case form (failure F5 in the main README). |
| `cost_after_exclusion_before_fix.json` | Replay of Milestone 2 failure F4 through the web API on 2026-12-01 (rule-only), before the fix: after excluding SRV-014, SRV-031 and SRV-032 at review, the summary still reports $13,067.63 per month while the 47 scheduled servers total $12,763.95. |
| `cost_after_exclusion_after_fix_local.json` | The same replay after the fix, on the local server: summary and active rows both $12,763.95 ($36,727.50 current), plus the plan API's transfer-time estimates. |
| `cost_after_exclusion_after_fix_live.json` | The same replay on the live CloudFront site after the final deploy. |
| `deploy_2026-12-01_redeploy_failed.log` | A code rollout that collided with a replaced EC2 instance's first boot (failure F6). |
| `deploy_2026-12-01_redeploy_fixed.log` | The re-run after the fix: in-place update, app healthy, same URL. |

Rebuild a run record yourself with
`python run_p1.py --dataset data/sample.csv --model bedrock:us.amazon.nova-pro-v1:0 --request "<request>" --yes`;
outputs go to `runs/<run_id>/`.
