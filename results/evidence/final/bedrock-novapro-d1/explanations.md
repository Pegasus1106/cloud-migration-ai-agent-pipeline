# Migration plan bedrock-novapro-d1

- Status: **ready_for_approval** 
- Dataset: `data/sample.csv`; wave limit 3,000 GB; target AWS (us-east-1)
- Waves: 11; dependencies split across waves: 14 of 38
- Estimated monthly cost: $37,533 today -> $13,068 on AWS (compute only; 20 servers exclude OS/DB license cost)

## Waves

**Wave 0** — 4 servers, 1,000 GB _(explanation: llm)_

Wave 0 moves 4 servers with a total transfer of 1000.0 GB, including the HR_Portal and QA_Tools applications. It is scheduled as the pilot wave to prove the process with whole, small, low-risk, isolated applications, and to keep directly dependent servers together.

**Wave 1** — 7 servers, 2,970 GB _(explanation: llm)_

Wave 1 moves 7 servers with a total transfer of 2970.0 GB, including the Payment_Gateway, CRM, Corp_Blog, and SharePoint applications. It is scheduled to hold early-migration requests and keep directly dependent servers together, with remaining capacity filled by priority: lower risk first, then higher projected savings.

**Wave 2** — 9 servers, 3,000 GB _(explanation: llm)_

Wave 2 moves 9 servers with a total transfer of 3000.0 GB, including the Active_Directory, BI_Analytics, SharePoint, ERP_System, Med_Records, and Jira applications. It is scheduled to continue applications whose calling servers moved in earlier waves and to keep directly dependent servers together, with remaining capacity filled by priority: lower risk first, then higher projected savings.

**Wave 3** — 3 servers, 45,000 GB _(explanation: llm)_

Wave 3 moves 3 servers with a total transfer of 45000.0 GB, including the Data_Warehouse application. It is scheduled because it is an indivisible dependency group larger than the wave limit, to continue applications whose calling servers moved in earlier waves, and to keep directly dependent servers together.

**Wave 4** — 6 servers, 3,000 GB _(explanation: llm)_

Wave 4 moves 6 servers with a total transfer of 3000.0 GB, including the ERP_System, POC_Archived, Jira, and File_Server applications. It is scheduled to continue applications whose calling servers moved in earlier waves and to keep directly dependent servers together, with remaining capacity filled by priority: lower risk first, then higher projected savings.

**Wave 5** — 1 servers, 5,000 GB _(explanation: llm)_

Wave 5 moves 1 server with a total transfer of 5000.0 GB, including the ERP_System application. It is scheduled because it is an indivisible dependency group larger than the wave limit and to continue applications whose calling servers moved in earlier waves.

**Wave 6** — 1 servers, 5,000 GB _(explanation: llm)_

Wave 6 moves the ERP_System application on the erp-db-standby server. It is scheduled here because it is part of one indivisible dependency group larger than the wave limit, so it is placed alone and continues applications whose calling servers moved in earlier waves.

**Wave 7** — 16 servers, 2,890 GB _(explanation: llm)_

Wave 7 moves 16 servers with applications including E-Commerce, Med_Records, Core_DNS, ERP_Dev, Unknown, Exchange, and Web_Test. It is scheduled here to keep directly dependent servers together in the same wave and to fill remaining capacity by priority: lower risk first, then higher projected savings.

**Wave 8** — 1 servers, 4,000 GB _(explanation: llm)_

Wave 8 moves the Med_Records application on the med-db-01 server. It is scheduled here because it is part of one indivisible dependency group larger than the wave limit, so it is placed alone and continues applications whose calling servers moved in earlier waves.

**Wave 9** — 1 servers, 2,000 GB _(explanation: llm)_

Wave 9 moves the E-Commerce application on the ecom-db-primary server. It is scheduled here to continue applications whose calling servers moved in earlier waves and to fill remaining capacity by priority: lower risk first, then higher projected savings.

**Wave 10** — 1 servers, 2,000 GB _(explanation: llm)_

Wave 10 moves the E-Commerce application on the ecom-db-replica server. It is scheduled here to continue applications whose calling servers moved in earlier waves and to fill remaining capacity by priority: lower risk first, then higher projected savings.

## High-risk servers

- **SRV-004** (pay-app-01, wave 1): High risk due to OS_EOL and COMPLIANCE.
- **SRV-005** (pay-db-01, wave 1): High risk due to OS_EOL, COMPLIANCE, and LARGE_DATA.
- **SRV-006** (old-test-01, wave 7): High risk due to OS_EOL.
- **SRV-007** (mail-exch-01, wave 7): High risk due to OS_EOL.
- **SRV-008** (crm-web-01, wave 1): High risk due to OS_EOL and EXTERNAL.
- **SRV-009** (crm-db-01, wave 1): High risk due to OS_EOL and EXTERNAL.
- **SRV-012** (dns-01, wave 7): High risk due to OS_EOL and IN_CYCLE.
- **SRV-013** (dns-02, wave 7): High risk due to OS_EOL and IN_CYCLE.
- **SRV-014** (erp-web-01, wave 4): High risk due to OS_EOL_SOON, COMPLIANCE, and DATA_GAPS.
- **SRV-015** (erp-web-02, wave 2): High risk due to OS_EOL_SOON and COMPLIANCE.
- **SRV-016** (erp-app-01, wave 4): High risk due to OS_EOL and COMPLIANCE.
- **SRV-017** (erp-app-02, wave 4): High risk due to OS_EOL and COMPLIANCE.
- **SRV-018** (erp-db-primary, wave 5): High risk due to OS_EOL, COMPLIANCE, and LARGE_DATA.
- **SRV-019** (erp-db-standby, wave 6): High risk due to OS_EOL (Oracle Linux 7 support ended 2024-12-31), COMPLIANCE (tagged SOX), and LARGE_DATA (5,000 GB to transfer).
- **SRV-020** (ecom-web-01, wave 7): High risk due to OS_EOL_SOON (Ubuntu 22.04 LTS support ends 2027-06-01) and COMPLIANCE (tagged PCI-DSS).
- **SRV-021** (ecom-web-02, wave 7): High risk due to OS_EOL_SOON (Ubuntu 22.04 LTS support ends 2027-06-01) and COMPLIANCE (tagged PCI-DSS).
- **SRV-022** (ecom-web-03, wave 7): High risk due to OS_EOL_SOON (Ubuntu 22.04 LTS support ends 2027-06-01) and COMPLIANCE (tagged PCI-DSS).
- **SRV-023** (ecom-web-04, wave 7): High risk due to OS_EOL_SOON (Ubuntu 22.04 LTS support ends 2027-06-01) and COMPLIANCE (tagged PCI-DSS).
- **SRV-024** (ecom-app-01, wave 7): High risk due to OS_EOL_SOON (Ubuntu 22.04 LTS support ends 2027-06-01) and COMPLIANCE (tagged PCI-DSS).
- **SRV-025** (ecom-app-02, wave 7): High risk due to OS_EOL_SOON (Ubuntu 22.04 LTS support ends 2027-06-01) and COMPLIANCE (tagged PCI-DSS).
- **SRV-026** (ecom-db-primary, wave 9): High risk due to COMPLIANCE (tagged PCI-DSS) and LARGE_DATA (2,000 GB to transfer).
- **SRV-027** (ecom-db-replica, wave 10): High risk due to COMPLIANCE (tagged PCI-DSS) and LARGE_DATA (2,000 GB to transfer).
- **SRV-028** (dev-erp-01, wave 7): High risk due to OS_EOL (Windows Server 2012 support ended 2023-10-10).
- **SRV-029** (dev-erp-db, wave 7): High risk due to OS_EOL (Oracle Linux 6 standard support ended 2021-03-31).
- **SRV-030** (old-poc-01, wave 4): High risk due to OS_EOL (RHEL 5 standard support ended 2017-03-31).
- **SRV-031** (test-web-05, wave 7): High risk due to OS_EOL (Ubuntu 18.04 LTS support ended 2023-05-31) and DATA_GAPS (missing values imputed).
- **SRV-033** (med-ui-01, wave 7): High risk due to OS_EOL (Windows Server 2008 R2 support ended 2020-01-14) and COMPLIANCE (tagged HIPAA).
- **SRV-034** (med-ui-02, wave 7): High risk due to OS_EOL and COMPLIANCE.
- **SRV-035** (med-app-01, wave 7): High risk due to OS_EOL and COMPLIANCE.
- **SRV-036** (med-app-02, wave 2): High risk due to OS_EOL and COMPLIANCE.
- **SRV-037** (med-db-01, wave 8): High risk due to OS_EOL, COMPLIANCE, and LARGE_DATA.
- **SRV-043** (jira-server-01, wave 2): High risk due to OS_EOL.
- **SRV-044** (jira-db-01, wave 4): High risk due to OS_EOL.
- **SRV-047** (sp-db-01, wave 2): High risk due to OS_EOL.

## Repair actions

- Round 1: SRV-042 m5.4xlarge -> r5.8xlarge ($1,471.68/mo) — Prefer the cheapest instance that fits and memory-optimized family due to RAM per vCPU being 8 GB or more. [repair_agent]
- Round 1: SRV-018 m5.4xlarge -> r5.4xlarge ($735.84/mo) — Prefer the cheapest instance that fits and memory-optimized family due to RAM per vCPU being 8 GB or more. [repair_agent]
- Round 1: SRV-019 m5.4xlarge -> r5.4xlarge ($735.84/mo) — Prefer the cheapest instance that fits and memory-optimized family due to RAM per vCPU being 8 GB or more. [repair_agent]
- Round 1: SRV-040 m5.4xlarge -> r5.8xlarge ($1,471.68/mo) — Prefer the cheapest instance that fits and memory-optimized family due to RAM per vCPU being 8 GB or more. [repair_agent]
- Round 1: SRV-041 m5.4xlarge -> r5.8xlarge ($1,471.68/mo) — Prefer the cheapest instance that fits and memory-optimized family due to RAM per vCPU being 8 GB or more. [repair_agent]

## Human review

- `VOLUME:SCC:SRV-040` (over_limit_group): The indivisible group SCC:SRV-040 requires 45,000 GB, which exceeds the 3,000 GB limit for wave 3. This is a significant issue as it far exceeds the limit, potentially causing delays or failures in the migration process. -> **approve_exception** by auto-policy
- `VOLUME:SCC:SRV-018` (over_limit_group): The indivisible group SCC:SRV-018 requires 5,000 GB, which exceeds the 3,000 GB limit for wave 5. This could lead to issues during the migration if not addressed. -> **approve_exception** by auto-policy
- `VOLUME:SCC:SRV-019` (over_limit_group): The indivisible group SCC:SRV-019 requires 5,000 GB, which exceeds the 3,000 GB limit for wave 6. This could lead to issues during the migration if not addressed. -> **approve_exception** by auto-policy
- `VOLUME:SCC:SRV-037` (over_limit_group): The indivisible group SCC:SRV-037 requires 4,000 GB, which exceeds the 3,000 GB limit for wave 8. This could lead to issues during the migration if not addressed. -> **approve_exception** by auto-policy
- `DATA_GAP:SRV-014` (data_gap): SRV-014 has incomplete discovery data, specifically missing Storage_GB information. This could impact the accuracy of the migration plan. -> **acknowledge** by auto-policy
- `DATA_GAP:SRV-031` (data_gap): SRV-031 has incomplete discovery data, specifically missing Allocated_vCPU information. This could impact the accuracy of the migration plan. -> **acknowledge** by auto-policy
- `DATA_GAP:SRV-032` (data_gap): SRV-032 has incomplete discovery data, specifically missing Allocated_RAM_GB information. This could impact the accuracy of the migration plan. -> **acknowledge** by auto-policy
