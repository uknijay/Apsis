# Engineering workflow

Use a short-lived branch from `main`. Keep changes inside the ownership boundaries in docs/architecture. Update contracts before changing service boundaries. Include a rollback approach for storage and lifecycle changes. Run the verification steps in docs/verification.md and provide redacted results in the pull request. Request independent review for authentication, controller and snapshot changes. Never attach workstation contents or credentials.

Contributions are accepted under the [MIT license](LICENSE). Use synthetic data and disposable installations. Hosted verification is manual. Never enable paid compute in CI.
