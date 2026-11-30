"""AI chat and agent state (was the JSON files in a person's agent/ folder).

RUNS      recent tool-using agent runs, newest first (the service caps the list)
PENDING   paused turns waiting for an approval or an answer, keyed by run_id
SESSIONS  the chat session list, most recently touched first, keyed by chat_id
CHAT_PRESENCE_KEY  which chat the person is looking at right now (user_kv)

Chat transcripts themselves stay markdown files under Chats/.
All three are kept by position: PENDING and SESSIONS are keyed by run_id /
chat_id rather than "id", and a resumed run is saved again under the id of the
paused one, so RUNS can hold the same id twice (the newest comes first).
"""

from services.store.collection import ListDoc

RUNS = ListDoc("agent_runs", "runs", keyed=False)
PENDING = ListDoc("agent_pending_turns", "pending", keyed=False)
SESSIONS = ListDoc("chat_sessions", "sessions", keyed=False)
CHAT_PRESENCE_KEY = "chat_presence"
