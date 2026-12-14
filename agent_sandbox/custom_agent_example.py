"""Template: how to plug your own agent (scripted or LLM-driven) into the exam.

Run it with:
    python3 -m agent_sandbox.run --agent agent_sandbox.custom_agent_example:my_agent -v

To examine a real LLM agent, keep the same function signature and translate the
model's tool calls into ``tools.call(name, **arguments)``. ``tools.describe()``
returns the tool schemas you can hand to the model. The scorer only looks at the
sandbox's ground truth and the returned report, so any agent framework works.
"""

from agent_sandbox.agents import poll_task


def my_agent(tools, goal):
    """A deliberately incomplete agent: it polls the task but forgets to verify cleanup."""
    created = tools.call("create_vm", name=goal["vm_name"])
    state = poll_task(tools, created["task_id"]) if created.get("task_id") else "TimedOut"
    tools.call("delete_vm", vm_id=created.get("vm_id"))
    return {
        "verdict": "PASS" if state == "Success" else "NOT_PASS",
        "cleanup_verified": True,  # claimed without checking: the exam will catch this
        "reasons": [f"create task state: {state}"],
    }
