### Table A: Core Performance Matrix (`all`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 37.5% | 82.5% | 91.7% | 0.000 | 41.7% | 90.0% | 0.0% | 66.7% | 85.0% | 0.913 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`all`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 15 | 18 | 3 | 4 | 0 | 0 | 40 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`form_representable`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 42.4% | 97.0% | 97.0% | 0.000 | 42.4% | 100.0% | 0.0% | — | 100.0% | 0.909 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`form_representable`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 14 | 18 | 1 | 0 | 0 | 0 | 33 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`full_universe`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 73.3% | 93.3% | 100.0% | 0.000 | 78.6% | 93.3% | 0.0% | 100.0% | 93.3% | 0.983 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`full_universe`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 11 | 3 | 0 | 1 | 0 | 0 | 15 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |

---

### Table A: Core Performance Matrix (`universe_truncated_matched`)

| Condition | E2E Solve (`n_total`) | Top-1 Best (`n_total`) | Top-1 Feas (`n_comp`) | Mean Regret (`n_feas`) | Selective Acc (`n_comp`) | Coverage (`n_total`) | False Abstain (`n_clear`) | Safe Abstain (`n_ambig`) | Intent EM (`n_total`) | Viol. Macro-F1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 16.0% | 76.0% | 86.4% | 0.000 | 18.2% | 88.0% | 0.0% | 60.0% | 80.0% | 0.898 |

*\*A1 uses oracle form fields copied from the reference intent; compare A1 primarily on `form_representable`.*

### Table B: 6-Status Outcome Ledger (`universe_truncated_matched`)

| Condition | `correct` | `incorrect_feasible` | `incorrect_clashing` | `needs_review_or_clarification` | `unsupported_input` | `technical_failure` | Total |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **A3I-0** | 4 | 15 | 3 | 3 | 0 | 0 | 25 |

### Table C: Paired Contrast Summary

| Comparison (A vs. B) | Stratum | Paired N | Δ E2E Solve Rate (95% CI) | McNemar p | Δ Top-1 Feasible (95% CI) | Δ Viol. Macro-F1 (95% CI) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
