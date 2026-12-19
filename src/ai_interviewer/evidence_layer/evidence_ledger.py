from copy import deepcopy


class EvidenceLedger:
    """Maintain structured evidence records for an interview."""

    def __init__(self):
        self._records = []

    def add(self, evidence: dict, verified: bool) -> bool:
        """Add evidence or update its existing verification status."""

        if not isinstance(evidence, dict):
            return False

        if type(verified) is not bool:
            return False

        for record in self._records:
            if record["evidence"] == evidence:
                record["verified"] = verified
                return True

        self._records.append({
            "evidence": deepcopy(evidence),
            "verified": verified,
        })

        return True

    def get_all(self) -> list:
        """Return all evidence records."""

        return deepcopy(self._records)

    def get_verified(self) -> list:
        """Return verified evidence records."""

        return [
            deepcopy(record)
            for record in self._records
            if record["verified"]
        ]

    def get_unverified(self) -> list:
        """Return unverified evidence records."""

        return [
            deepcopy(record)
            for record in self._records
            if not record["verified"]
        ]

    def count(self) -> int:
        """Return the total number of evidence records."""

        return len(self._records)


