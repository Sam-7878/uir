# `uir_security` Architecture and Specification Docs

Project-wide security specifications and contract assumptions for `uir_security`:

- [SECURITY_MODEL_V4_2.md](SECURITY_MODEL_V4_2.md): HETE security reference interpreter V4.2, typed vs. minimal guard boundary, and scoped limitations.
- [SECURITY_MODEL_V4.md](SECURITY_MODEL_V4.md): HETE security reinforcement V4 specification and invariants `I1`–`I4`.
- [TCB_ASSUMPTIONS.md](TCB_ASSUMPTIONS.md): Trusted computing base boundaries and production threats out of scope for finite harness tests.
- [RESOURCE_SEMANTICS.md](RESOURCE_SEMANTICS.md): Preflight, checkpoint, post-call, and HTTP transport timeout semantics.
- [INVARIANT_TEST_MATRIX.md](INVARIANT_TEST_MATRIX.md): Perturbation matrix and retained counterexamples mapped to regression tests.

Cross-project architecture and core IR references live at repository root:
- [HETE UIR-v2 Zero-Trust Security Architecture](../../../docs/architecture/uir_security/HETE_UIR_SECURITY_ARCHITECTURE.md)
- [UIR Core Typed IR v0.1 Spec](../../../docs/architecture/uir_base/UIR_Core_Typed_IR_v0.1_Spec.md)
- [Repository Project Layout](../../../docs/architecture/uir_base/PROJECT_LAYOUT.md)
