"""Read CRC-verified day files from an incomplete, locally saved ZIP."""

import argparse
import json
from mmap import ACCESS_READ, mmap
from pathlib import Path
import re
import struct
from zipfile import ZIP_STORED, ZipFile
import zlib

from Stragety.ArchiveRotation.date_scope import validate_years


HEADER = struct.Struct('<4s5H3L2H')
MAGIC = b'PK\x03\x04'
MAX_BYTES = 128 * 1024 * 1024
DAY_NAME = re.compile(rb'\d{8}\.parquet')


def local_entries(data, year):
    cursor = 0
    size = len(data)
    while cursor + HEADER.size <= size:
        pos = data.find(MAGIC, cursor)
        if pos < 0 or pos + HEADER.size > size:
            return
        fields = HEADER.unpack_from(data, pos)
        sig, _, flags, method, _, _, crc, compressed, plain, name_size, extra_size = fields
        cursor = pos + len(MAGIC)
        if (sig != MAGIC or flags or method != 8 or name_size != 16
                or not 0 < compressed <= MAX_BYTES or not 0 < plain <= MAX_BYTES):
            continue
        name_start = pos + HEADER.size
        name = data[name_start:name_start + name_size]
        if not DAY_NAME.fullmatch(name) or int(name[:4]) != year:
            continue
        offset = name_start + name_size + extra_size
        if offset + compressed > size:
            continue
        yield name.decode('ascii'), offset, compressed, plain, crc
        cursor = offset + compressed


def recover(path, target, year):
    validate_years((year,))
    if target.exists():
        raise FileExistsError(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    stage = target.with_suffix('.tmp')
    keep = []
    rejected = []
    with path.open('rb') as stream, ZipFile(stage, 'w', ZIP_STORED) as archive:
        with mmap(stream.fileno(), 0, access=ACCESS_READ) as data:
            index = list(local_entries(data, year))
        if len({item[0] for item in index}) != len(index):
            raise ValueError('archive contains repeated trading-day headers')
        print(f'{year}: found {len(index)} local headers', flush=True)
        for day, offset, compressed, plain, crc in index:
            stream.seek(offset)
            decoder = zlib.decompressobj(-zlib.MAX_WBITS)
            try:
                payload = decoder.decompress(stream.read(compressed), plain + 1)
            except zlib.error:
                rejected.append(day)
                continue
            if (not decoder.eof or decoder.unused_data or len(payload) != plain
                    or zlib.crc32(payload) != crc or payload[:4] != b'PAR1' or payload[-4:] != b'PAR1'):
                rejected.append(day)
                continue
            archive.writestr(day, payload)
            keep.append(day)
    if not keep:
        raise ValueError(f'no CRC-verified day files in {path}')
    stage.replace(target)
    report = dict(source=str(path), recovered=len(keep), headers=len(index),
                  recovered_days=sorted(int(name[:8]) for name in keep),
                  rejected_days=sorted(int(name[:8]) for name in rejected))
    target.with_suffix('.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'{year}: recovered {len(keep)} day files; rejected {len(rejected)}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--year', type=int, required=True)
    args = parser.parse_args()
    recover(args.source, args.output / f'{args.year}.zip', args.year)


if __name__ == '__main__':
    main()
