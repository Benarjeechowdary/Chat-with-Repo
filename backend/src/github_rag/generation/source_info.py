def extract_sources(documents):

    sources = []
    seen = set()

    for doc in documents:

        metadata = doc.metadata

        file_path = metadata.get("file_path")

        if not file_path:
            continue

        start_line = metadata.get("start_line")
        end_line = metadata.get("end_line")

        # Avoid duplicate source chunks
        source_key = (file_path, start_line, end_line)

        if source_key in seen:
            continue

        seen.add(source_key)

        owner = metadata.get("owner")
        repository = metadata.get("repository")
        branch = metadata.get("branch", "main")

        github_url = None

        if owner and repository:
            github_url = (
                f"https://github.com/{owner}/{repository}"
                f"/blob/{branch}/{file_path}"
            )

            if start_line is not None:
                github_url += f"#L{start_line}"

                if end_line is not None:
                    github_url += f"-L{end_line}"

        sources.append({
            "file_path": file_path,
            "start_line": start_line,
            "end_line": end_line,
            "chunk_index": metadata.get("chunk_index"),
            "github_url": github_url
        })

    return sources