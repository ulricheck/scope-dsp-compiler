# Copy one prompt per session

## Coordinator
Read AGENTS.md, README.md, SPEC.md, STATUS.md and roles/coordinator.md. Check existing branches and worktrees. Run the baseline tests and reference check. Record the actual CPU, memory and process quotas. Coordinate decoder, machine and oracle work on their assigned branches. If worker sessions are already active, do not duplicate them. If delegation is supported and requested, start the three roles in separate working directories. Otherwise prepare and test the integration harness independently and report which sessions need starting. Keep STUDIOPC untouched. Target G1 and G2 only. Record evidence and remaining failures in STATUS.md.

## Decoder
Read AGENTS.md, SPEC.md and roles/decoder.md. Confirm branch lab/decoder. Implement G1 in decoder/ only. Pin sources and provide original instruction fixtures with page evidence. Do not assume related SHARC variants are identical. Commit tested work and report the commit and unresolved cases.

## Machine
Read AGENTS.md, SPEC.md and roles/machine.md. Confirm branch lab/machine. Implement G1 in machine/ against logical instructions, without waiting for decoder work. Prove error atomicity and source/destination aliasing. Commit tested work and document numeric scope.

## Oracle
Read AGENTS.md, SPEC.md and roles/oracle.md. Confirm branch lab/oracle. Implement G1 independent numerical vectors and validation in oracle/ only. Use exact arithmetic for the restricted cases. Do not read the other workers' implementations to construct expected outputs. Commit reproducible tests and document the measurement exchange.
