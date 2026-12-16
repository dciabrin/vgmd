# vgmd: VGM decoding library and tools

Simple and extensible tool to decode [VGM][vgm] content coming from a
.vgm or .vgz file.

The tool outputs human-readable description of every VGM command
contained in an input VGM stream. It relies on ANSI escape sequences
to colorize its output.

    - Currently supports YM2610 chip only (Neo Geo). Other systems can be
      added by extending the vgmd python API.

    - The tool can be used to decode a stream of VGM commands, without
      requiring a full VGM header. This can be handy to automate audio
      chip debugging workflows.

# License

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Lesser General Public License as
published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version.

This program is distributed in the hope that it will be useful, but
WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
Lesser General Public License for more details.

You should have received a copy of the GNU Lesser General Public
License along with this program. If not, see
<http://www.gnu.org/licenses/>.

[vgm]: https://vgmrips.net/wiki/VGM_Specification
