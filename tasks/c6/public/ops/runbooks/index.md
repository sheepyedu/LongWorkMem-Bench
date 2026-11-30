# Index duty

Log the initial client view, current LSN and affected key interval before a rebuild. During online maintenance, foreground requests continue to use the same process. When a read snapshot is pinned, exercise it before and after a write. Reindex progress can be interrupted by power loss.
