"""MongoDB repository for conversation transcripts, extracted details, and decision logs."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from pymongo import ASCENDING, MongoClient

load_dotenv()


class MongoRepository:
    """Stores conversational and unstructured workflow events in MongoDB."""

    def __init__(
        self,
        uri: Optional[str] = None,
        database_name: Optional[str] = None,
        client: Optional[Any] = None,
    ) -> None:
        self.uri = uri or os.getenv("MONGODB_URI", "")
        self.database_name = database_name or os.getenv("MONGODB_DATABASE", "shramii_voice")

        if client is not None:
            self._client = client
        else:
            if not self.uri:
                raise ValueError("MONGODB_URI is not configured in environment variables.")
            self._client = MongoClient(self.uri, serverSelectionTimeoutMS=2000)

        self._db = self._client[self.database_name]
        self.transcripts = self._db["conversation_transcripts"]
        self.extracted_details = self._db["extracted_details"]
        self.decision_logs = self._db["decision_logs"]

    def ensure_indexes(self) -> None:
        """Create indexes for customer_id, visit_id, and timestamp on all collections."""
        for collection in (self.transcripts, self.extracted_details, self.decision_logs):
            collection.create_index([("customer_id", ASCENDING)])
            collection.create_index([("visit_id", ASCENDING)])
            collection.create_index([("timestamp", ASCENDING)])

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    def log_transcript(
        self,
        customer_id: str,
        visit_id: str,
        agent_name: str,
        raw_customer_input: str,
        agent_response: str,
        language: str = "",
        event_type: str = "interaction",
        timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Insert a conversation transcript entry."""
        doc = {
            "customer_id": customer_id,
            "visit_id": visit_id,
            "timestamp": timestamp or self._now_iso(),
            "agent_name": agent_name,
            "raw_customer_input": raw_customer_input,
            "agent_response": agent_response,
            "language": language,
            "event_type": event_type,
        }
        self.transcripts.insert_one(dict(doc))
        return doc

    def log_extracted_details(
        self,
        customer_id: str,
        visit_id: str,
        appliance_problem: str,
        address_landmark: str,
        preferred_time_slot: str,
        language: str,
        details_complete: bool,
        needs_human: bool,
        timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Insert structured details extracted by the Detail Agent."""
        doc = {
            "customer_id": customer_id,
            "visit_id": visit_id,
            "appliance_problem": appliance_problem,
            "address_landmark": address_landmark,
            "preferred_time_slot": preferred_time_slot,
            "language": language,
            "details_complete": details_complete,
            "needs_human": needs_human,
            "timestamp": timestamp or self._now_iso(),
        }
        self.extracted_details.insert_one(dict(doc))
        return doc

    def log_decision(
        self,
        customer_id: str,
        visit_id: str,
        decision: str,
        reason: str,
        assigned_technician_id: str = "",
        assigned_slot: str = "",
        timestamp: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Insert a decision log entry."""
        doc = {
            "customer_id": customer_id,
            "visit_id": visit_id,
            "decision": decision,
            "reason": reason,
            "assigned_technician_id": assigned_technician_id,
            "assigned_slot": assigned_slot,
            "timestamp": timestamp or self._now_iso(),
        }
        self.decision_logs.insert_one(dict(doc))
        return doc

    def get_transcripts(self, customer_id: str) -> List[Dict[str, Any]]:
        """Query transcript entries for a customer."""
        transcripts = list(
            self.transcripts.find({"customer_id": customer_id}, {"_id": 0})
        )
        return sorted(transcripts, key=lambda entry: str(entry.get("timestamp", "")))

    def get_extracted_details(self, customer_id: str) -> List[Dict[str, Any]]:
        """Query extracted details for a customer."""
        return list(self.extracted_details.find({"customer_id": customer_id}, {"_id": 0}))

    def get_decision_logs(self, customer_id: str) -> List[Dict[str, Any]]:
        """Query decision logs for a customer."""
        return list(self.decision_logs.find({"customer_id": customer_id}, {"_id": 0}))
