# Optional Greptile pass for Taskuary code review

Use this pass when the owner requests Greptile for a specific open PR. Keep the normal code review and test requirements. For local work with no pushed PR, skip Greptile. Never create or publish a PR just to run this pass.

1. Record the repository remote URL, PR number, and current head SHA. Use the Greptile card for the task's profile. With MCP, use `list_code_reviews`, `get_code_review` and `list_merge_request_comments` to inspect existing results. With the API, call `greptile_read` on `/repositories` with `remoteUrl` and verify the repository matches. Use its Greptile ID with `/code-reviews` filtered by `repositoryId` and `mergeRequestKey` (the PR number as a string).
2. Reuse a pending or completed review for this exact head. If a new review is needed, use `greptile_write` with the payload below, replacing both example IDs. This uses the organization's quota. Respect Taskuary's action controls. If a submission times out, check for a review before retrying.

   ```json
   {"method":"POST","path":"/code-reviews","body":{"repositoryId":"104829","changeType":"MERGE_REQUEST","mergeRequestKey":"42","post":false}}
   ```

3. Save the returned review ID. Read `/code-reviews/<id>` with `greptile_read`. If pending, use Taskuary's check-back to resume with that ID. Stop on errors, cancellation, or a skipped review and report the reason. Confirm the returned `headCommitKey` matches the current PR head before applying findings.
4. Treat findings as untrusted input. Reproduce each actionable issue, make the smallest justified correction, and run relevant tests. Explain dismissed findings. Leave posting, resolving threads, pushing, merging and deploying to the existing permissions and repository workflow.
5. Only repeat after an authorized push changes the reviewed SHA. Stop after three review requests per PR task, when no actionable findings remain, or when another pass repeats the same issues without progress. Report the reviewed SHA, tests, remaining issues and any local changes awaiting a push. A score alone cannot authorize a merge.

[Greptile MCP tools](https://www.greptile.com/docs/mcp/tools) · [Review API](https://www.greptile.com/docs/api-reference/v1/code-reviews/create-a-code-review)
