### Table A: Core Performance Matrix (`all`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 32.0% | 78.5% | 94.2% | 0.003 | 37.0% | 86.5% | 0.0% | 75.0% | 81.5% | 0.918 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`all`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 64 | 99 | 10 | 27 | 0 | 0 | 200 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`form_representable`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 37.5% | 95.6% | 99.4% | 0.003 | 37.5% | 100.0% | 0.0% | — | 97.5% | 0.916 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`form_representable`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 60 | 99 | 1 | 0 | 0 | 0 | 160 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`full_universe`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 41.5% | 58.5% | 86.6% | 0.005 | 58.2% | 71.3% | 0.0% | 75.0% | 63.8% | 0.973 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`full_universe`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 39 | 19 | 9 | 27 | 0 | 0 | 94 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`universe_truncated_matched`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 23.6% | 96.2% | 99.1% | 0.001 | 23.6% | 100.0% | 0.0% | — | 97.2% | 0.909 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`universe_truncated_matched`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 25 | 80 | 1 | 0 | 0 | 0 | 106 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
