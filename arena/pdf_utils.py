import textwrap


def _escape_pdf_text(text):
    clean = (
        str(text)
        .replace('\u20b9', 'Rs. ')
        .replace('\u2013', '-')
        .replace('\u2014', '-')
        .replace('\u2018', "'")
        .replace('\u2019', "'")
        .replace('\u201c', '"')
        .replace('\u201d', '"')
    )
    clean = clean.encode('latin-1', errors='replace').decode('latin-1')
    return clean.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


def build_pdf(title, sections):
    """Generate a simple, multi-page PDF document from a title and (heading, lines) sections."""
    page_width = 595
    page_height = 842
    left_margin = 50
    top_y = 785
    bottom_y = 55

    pages_ops = [[]]
    y = top_y

    def add_line(text, font='F1', size=11, leading=16, indent=0):
        nonlocal y
        if y < bottom_y:
            pages_ops.append([])
            y = top_y
        escaped = _escape_pdf_text(text)
        x = left_margin + indent
        pages_ops[-1].append(
            f"BT /{font} {size} Tf 1 0 0 1 {x} {y} Tm ({escaped}) Tj ET"
        )
        y -= leading

    add_line(title, font='F2', size=18, leading=26)
    y -= 4

    for heading, lines in sections:
        if y < bottom_y + 40:
            pages_ops.append([])
            y = top_y
        if heading:
            for h_line in textwrap.wrap(str(heading), width=68) or ['']:
                add_line(h_line, font='F2', size=13, leading=19)
            y -= 2

        for raw_line in lines:
            wrapped = textwrap.wrap(str(raw_line), width=82) or ['']
            for idx, w_line in enumerate(wrapped):
                indent = 12 if str(raw_line).startswith('- ') and idx > 0 else 0
                add_line(w_line, font='F1', size=10.5, leading=15, indent=indent)

        y -= 10

    # Assemble PDF objects:
    # 1: Catalog, 2: Pages, 3: Font Helvetica, 4: Font Helvetica-Bold,
    # followed by pairs of (Page, Content) objects.
    objects = []
    num_pages = len(pages_ops)
    page_obj_ids = [5 + i * 2 for i in range(num_pages)]

    objects.append("<< /Type /Catalog /Pages 2 0 R >>")
    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(f"<< /Type /Pages /Kids [ {kids_str} ] /Count {num_pages} >>")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")

    for i, ops in enumerate(pages_ops):
        page_id = 5 + i * 2
        content_id = page_id + 1
        stream_str = "\n".join(ops)
        stream_bytes = stream_str.encode('latin-1', errors='replace')
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {page_width} {page_height}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        )
        objects.append(
            f"<< /Length {len(stream_bytes)} >>\nstream\n{stream_str}\nendstream"
        )

    pdf_chunks = [b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"]
    offsets = [0]
    current_offset = len(pdf_chunks[0])

    for obj_num, obj_body in enumerate(objects, start=1):
        offsets.append(current_offset)
        entry = f"{obj_num} 0 obj\n{obj_body}\nendobj\n".encode('latin-1')
        pdf_chunks.append(entry)
        current_offset += len(entry)

    xref_offset = current_offset
    xref_lines = [f"xref\n0 {len(objects) + 1}\n", "0000000000 65535 f \n"]
    for off in offsets[1:]:
        xref_lines.append(f"{off:010d} 00000 n \n")

    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    )
    pdf_chunks.append("".join(xref_lines).encode('latin-1'))
    pdf_chunks.append(trailer.encode('latin-1'))
    return b"".join(pdf_chunks)
