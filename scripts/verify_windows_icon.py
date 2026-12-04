"""Verify that a frozen Windows executable actually contains a usable icon resource."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import pefile

RT_ICON = 3
RT_GROUP_ICON = 14


def verify(executable: Path) -> tuple[int, int]:
    if not executable.is_file():
        raise FileNotFoundError(executable)
    pe = pefile.PE(str(executable), fast_load=False)
    try:
        pe.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]
        )
        root = getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None)
        if root is None:
            raise ValueError("Executable has no PE resource directory")

        icon_ids: set[int] = set()
        group_entries = []
        for resource_type in root.entries:
            if resource_type.id == RT_ICON and resource_type.directory:
                icon_ids.update(
                    entry.id for entry in resource_type.directory.entries if entry.id is not None
                )
            elif resource_type.id == RT_GROUP_ICON and resource_type.directory:
                group_entries.extend(resource_type.directory.entries)

        if not icon_ids or not group_entries:
            raise ValueError("Executable is missing RT_ICON or RT_GROUP_ICON resources")

        group_count = 0
        icon_reference_count = 0
        for group in group_entries:
            if not group.directory:
                continue
            for language in group.directory.entries:
                data = language.data.struct
                blob = pe.get_data(data.OffsetToData, data.Size)
                if len(blob) < 6:
                    continue
                reserved, resource_type, count = struct.unpack_from("<HHH", blob, 0)
                if reserved != 0 or resource_type != 1 or count < 1:
                    continue
                valid_refs = 0
                for index in range(count):
                    offset = 6 + index * 14
                    if offset + 14 > len(blob):
                        break
                    icon_id = struct.unpack_from("<H", blob, offset + 12)[0]
                    if icon_id in icon_ids:
                        valid_refs += 1
                if valid_refs:
                    group_count += 1
                    icon_reference_count += valid_refs
        if group_count < 1 or icon_reference_count < 1:
            raise ValueError("Executable's icon group does not reference any embedded icon images")
        return group_count, icon_reference_count
    finally:
        pe.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: verify_windows_icon.py <Pixelscroll.exe>")
    groups, images = verify(Path(sys.argv[1]))
    print(f"Windows icon resource verified: {groups} icon group(s), {images} image reference(s).")
