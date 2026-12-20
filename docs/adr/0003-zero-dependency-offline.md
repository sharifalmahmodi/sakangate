# ADR 0003: Zero-dependency offline runtime

Post-earthquake connectivity and power are unreliable, and the target
machine may be an old laptop. The runtime is Python standard library only,
the model is one JSON file, and training (numpy) is a separate script.
Any coordinator can read every line that produced a gate.
