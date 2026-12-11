"""Bound large CI selector observations, never application data or choices."""


def selector_probe_view(entry_count, full_rows, rendered_rows, rect):
    if entry_count <= 2000:
        rows = full_rows()
        assert len(rows) == entry_count
        return {
            'rows': rows,
            'entry_count': entry_count,
            'rows_scope': 'ALL_ENTRIES',
            'rows_complete': True,
        }
    rows = [
        {
            'id': key,
            'name': name,
            'index': getattr(widget, 'option_index', None),
            'view_uid': widget.uid,
            'rect': rect(widget),
        }
        for key, name, widget in rendered_rows
    ]
    return {
        'rows': rows,
        'entry_count': entry_count,
        'rows_scope': 'RENDERED_ROWS_ONLY_LARGE_SELECTOR',
        'rows_complete': False,
    }
