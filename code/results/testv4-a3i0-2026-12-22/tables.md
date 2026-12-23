### Table A: Core Performance Matrix (`all`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 29.5% | 69.0% | 92.1% | 0.002 | 38.8% | 76.0% | 0.0% | 75.0% | 73.0% | 0.925 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`all`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 59 | 81 | 12 | 27 | 0 | 21 | 200 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`form_representable`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 35.0% | 83.8% | 97.1% | 0.002 | 40.0% | 87.5% | 0.0% | — | 86.2% | 0.923 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`form_representable`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 56 | 80 | 4 | 0 | 0 | 20 | 160 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`full_universe`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 41.6% | 61.0% | 92.5% | 0.004 | 60.4% | 68.8% | 0.0% | 84.2% | 67.5% | 0.949 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`full_universe`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 32 | 17 | 4 | 16 | 0 | 8 | 77 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`universe_truncated_matched`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 22.0% | 74.0% | 91.9% | 0.000 | 27.3% | 80.5% | 0.0% | 64.7% | 76.4% | 0.919 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`universe_truncated_matched`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 27 | 64 | 8 | 11 | 0 | 13 | 123 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
