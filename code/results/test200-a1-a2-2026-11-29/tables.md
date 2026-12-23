### Table A: Core Performance Matrix (`all`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A1*** | 12.0% | 12.0% | 34.4% | 0.130 | 15.0% | 80.0% | 0.0% | 0.0% | — | — |
| **A2** | 79.5% | 80.0% | 94.1% | 0.000 | 93.5% | 85.0% | 1.2% | 69.4% | 81.5% | 0.999 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`all`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A1*** | 24 | 31 | 105 | 0 | 40 | 0 | 200 |
| **A2** | 159 | 1 | 10 | 27 | 3 | 0 | 200 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`form_representable`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A1*** | 15.0% | 15.0% | 34.4% | 0.130 | 15.0% | 100.0% | 0.0% | — | — | — |
| **A2** | 96.9% | 97.5% | 98.7% | 0.000 | 98.1% | 98.8% | 1.2% | — | 96.9% | 0.999 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`form_representable`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A1*** | 24 | 31 | 105 | 0 | 0 | 0 | 160 |
| **A2** | 155 | 1 | 2 | 2 | 0 | 0 | 160 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`full_universe`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A1*** | 12.0% | 12.0% | 34.4% | 0.130 | 15.0% | 80.0% | 0.0% | 0.0% | — | — |
| **A2** | 79.5% | 80.0% | 94.1% | 0.000 | 93.5% | 85.0% | 1.2% | 69.4% | 81.5% | 0.999 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`full_universe`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A1*** | 24 | 31 | 105 | 0 | 40 | 0 | 200 |
| **A2** | 159 | 1 | 10 | 27 | 3 | 0 | 200 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`universe_truncated_matched`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A1*** | — | — | — | — | — | — | — | — | — | — |
| **A2** | — | — | — | — | — | — | — | — | — | — |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`universe_truncated_matched`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A1*** | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **A2** | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
