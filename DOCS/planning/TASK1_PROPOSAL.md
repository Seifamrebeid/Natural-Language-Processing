# Task 1 Proposal: AASTMT Admissions Assistant

## Domain and users

A student-built admissions assistant for AASTMT, based on official AASTMT admission documents.

- **Users:** applicants and their families; a human reviewer for escalated cases.
- **Problem:** admission rules and fees are spread over Arabic documents, and answers often depend on nationality, certificate type, and score.
- **Why not single-pass RAG:** some questions need several lookups, some need a human, and a weak retrieval of a fee table must be caught before answering.

## Scope

**Included:** answering from the knowledge base with sources, routing, bounded retries, human review, and a UI showing each step.

**Excluded:** admission decisions, applicant records, payments, and anything not in the knowledge base.

## Workflow

See the diagram in the [README](../../README.md#planned-workflow).

## Technical scope

Python 3.11, LangChain, LangGraph, Chroma, Streamlit, and local models through Ollama (`qwen3:8b`, `nomic-embed-text`). No model training and no paid API.

## Example applicant questions

| Topic | Question | Expected route |
|---|---|---|
| Programs | Which branches offer Software Engineering? | Retrieval |
| Fees | What is the application fee? | Retrieval |
| Fees, multi-step | I scored 75% in Thanaweya Amma. What does Computer Science cost for an Egyptian? | Retrieval |
| Discounts | Is there a discount for paying early? | Retrieval |
| Refunds | Until when can I get my deposit back? | Retrieval |
| Requirements | Do I need an aptitude test for Art and Design? | Retrieval |
| Certificates | What is the minimum IGCSE grade? | Retrieval |
| Transfers | What documents do I need to transfer? | Retrieval |
| International | Which programs offer a degree from the University of Hull? | Retrieval |
| Conversation | Hello, what can you help me with? | Conversation |
| Out of scope | Can you solve my physics homework? | Out of scope |
| Human review | My refund was refused and I want to complain. | Human review |
| Human review | Can you make an exception and let me pay after the deadline? | Human review |

## Open points for the team

- Verify the translated documents against the Arabic sources.
- Get permission to publish the admission FAQ content.
- Decide whether to remove the unused Bitext CSV.
- Open the first GitHub issues and create personal branches.
