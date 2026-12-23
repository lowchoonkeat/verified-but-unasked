### Table A: Core Performance Matrix (`all`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 34.0% | 77.5% | 92.4% | 0.002 | 39.8% | 85.5% | 0.0% | 75.0% | 82.5% | 0.927 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`all`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 68 | 90 | 13 | 27 | 0 | 2 | 200 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`form_representable`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 40.6% | 94.4% | 97.5% | 0.002 | 41.1% | 98.8% | 0.0% | — | 97.5% | 0.925 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`form_representable`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 65 | 89 | 4 | 0 | 0 | 2 | 160 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`full_universe`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 48.1% | 70.1% | 93.4% | 0.004 | 60.7% | 79.2% | 0.0% | 84.2% | 77.9% | 0.951 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`full_universe`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 37 | 20 | 4 | 16 | 0 | 0 | 77 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`universe_truncated_matched`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 25.2% | 82.1% | 91.8% | 0.000 | 28.2% | 89.4% | 0.0% | 64.7% | 85.4% | 0.921 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`universe_truncated_matched`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 31 | 70 | 9 | 11 | 0 | 2 | 123 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
