"""Friendly names for the pydantic models generated from spec/schemas.

The generated modules live in ``core.models`` and are produced by
``tools/gen_models.py``. Class names there follow schema titles, which are long;
this module gives each top-level schema a short, stable name and a lookup table
from schema file stem to model class.
"""

from __future__ import annotations

from pydantic import BaseModel

from .models import (
    approval_schema,
    artifact_schema,
    attempt_schema,
    candidate_schema,
    capability_contract_schema,
    change_request_schema,
    claim_schema,
    eval_result_schema,
    eval_suite_schema,
    event_schema,
    experiment_schema,
    grant_schema,
    lockfile_schema,
    objection_schema,
    obligation_schema,
    package_manifest_schema,
    review_schema,
    role_contract_schema,
    run_bundle_schema,
    source_schema,
    task_schema,
    workflow_schema,
)

Approval = approval_schema.OneUseApprovalBoundToAnExactAction
Artifact = artifact_schema.ArtifactContentAddressedImmutable
Attempt = attempt_schema.AttemptEffectLedgerRow
Candidate = candidate_schema.IdeationCandidate
CapabilityContract = capability_contract_schema.CapabilityContractTheReplaceableUnit
ChangeRequest = change_request_schema.ChangeRequestHumanOrSourceChange
Claim = claim_schema.ClaimAtomicWithSupportReproductionLevelAndDependencies
EvalResult = eval_result_schema.EvaluationResultPerArmPerTaskPerRepeatNeverAggregatedOnly
EvalSuite = eval_suite_schema.EvaluationSuiteFrozenTaskPack
Event = event_schema.EventAppendOnlyLogEntry
Experiment = experiment_schema.ExperimentContractSealedBeforeExecution
Grant = grant_schema.CapabilityGrantIssuedOnlyByTheController
Lockfile = lockfile_schema.CatalogueLockFrozenPerRun
Objection = objection_schema.Objection
Obligation = obligation_schema.ObligationTypedUnitOfRequiredEvidenceWork
PackageManifest = package_manifest_schema.PackageManifestAgentigenceYamlAsJson
Review = review_schema.ReviewVerdictWithIndependenceProfile
RoleContract = role_contract_schema.RoleContractFoundingLibraryEntry
RunBundle = run_bundle_schema.RunBundleManifestBundleJson
Source = source_schema.SourceRecord
Task = task_schema.TaskCompiledNodeInstance
Workflow = workflow_schema.WorkflowPackageGraph

#: schema file stem (``claim`` for ``claim.schema.json``) -> model class
MODELS_BY_SCHEMA: dict[str, type[BaseModel]] = {
    "approval": Approval,
    "artifact": Artifact,
    "attempt": Attempt,
    "candidate": Candidate,
    "capability-contract": CapabilityContract,
    "change-request": ChangeRequest,
    "claim": Claim,
    "eval-result": EvalResult,
    "eval-suite": EvalSuite,
    "event": Event,
    "experiment": Experiment,
    "grant": Grant,
    "lockfile": Lockfile,
    "objection": Objection,
    "obligation": Obligation,
    "package-manifest": PackageManifest,
    "review": Review,
    "role-contract": RoleContract,
    "run-bundle": RunBundle,
    "source": Source,
    "task": Task,
    "workflow": Workflow,
}

__all__ = [
    "MODELS_BY_SCHEMA",
    "Approval",
    "Artifact",
    "Attempt",
    "Candidate",
    "CapabilityContract",
    "ChangeRequest",
    "Claim",
    "EvalResult",
    "EvalSuite",
    "Event",
    "Experiment",
    "Grant",
    "Lockfile",
    "Objection",
    "Obligation",
    "PackageManifest",
    "Review",
    "RoleContract",
    "RunBundle",
    "Source",
    "Task",
    "Workflow",
]
