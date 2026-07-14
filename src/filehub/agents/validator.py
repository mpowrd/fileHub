from ..core.models import ClassificationDecision, DecisionStatus


class Validator:
    def __init__(self, confidence_threshold: float = 0.9):
        self.threshold = confidence_threshold

    def validate(self, decision: ClassificationDecision) -> ClassificationDecision:
        if decision.confidence >= self.threshold:
            decision.status = DecisionStatus.AUTO_MOVE
        elif decision.confidence >= 0.5:
            decision.status = DecisionStatus.NEEDS_REVIEW
        else:
            decision.status = DecisionStatus.QUARANTINE

        return decision
