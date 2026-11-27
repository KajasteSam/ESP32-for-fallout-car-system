# COBS Test Matrix

## Decode

| Category | Test | Input | Expected |
|---|---|---|---|
| Happy path | `test_decode_single_block_without_zeros_returns_payload` | `04 11 22 33` | ok=true, output=`11 22 33` |
| Happy path | `test_decode_block_boundary_inserts_zero_between_blocks` | `03 11 22 02 33` | ok=true, output=`11 22 00 33` |
| Happy path | `test_decode_marker_01_returns_empty_payload` | `01` | ok=true, output length=0 |
| Boundary | `test_decode_ff_block_does_not_insert_zero` | `FF + 254 bytes` | ok=true, output length=254 |
| Invalid | `test_decode_empty_input_returns_false` | length=0 | ok=false |
| Invalid | `test_decode_code_zero_returns_false` | starts with `00` | ok=false |
| Invalid | `test_decode_code_exceeds_remaining_input_returns_false` | `03 11` | ok=false |
| Boundary | `test_decode_output_too_small_for_copy_returns_false` | copy needs 2, cap=1 | ok=false |
| Boundary | `test_decode_output_too_small_for_inserted_zero_returns_false` | needs inserted zero, cap too small | ok=false |
| Invalid args | `test_decode_null_input_returns_false` | input=NULL | ok=false |
| Invalid args | `test_decode_null_output_returns_false` | output=NULL | ok=false |
| Invalid args | `test_decode_null_output_length_returns_false` | output_length=NULL | ok=false |

## Encode

| Category | Test | Input | Expected |
|---|---|---|---|
| Happy path | `test_encode_empty_payload_returns_single_marker_01` | length=0 | ok=true, output=`01` |
| Happy path | `test_encode_single_block_without_zeros_returns_code_plus_data` | `11 22 33` | ok=true, output=`04 11 22 33` |
| Happy path | `test_encode_zero_in_payload_starts_new_block` | `11 00 22` | ok=true, output=`02 11 02 22` |
| Boundary | `test_encode_254_bytes_without_zero_starts_with_ff` | 254 bytes no zero | ok=true, output starts with `FF` |
| Invalid args | `test_encode_null_input_returns_false` | input=NULL | ok=false |
| Invalid args | `test_encode_null_output_returns_false` | output=NULL | ok=false |
| Invalid args | `test_encode_null_output_length_returns_false` | output_length=NULL | ok=false |
| Boundary | `test_encode_empty_payload_with_zero_capacity_returns_false` | length=0, cap=0 | ok=false |
| Boundary | `test_encode_payload_with_too_small_output_returns_false` | 1 byte input, cap=1 | ok=false |

## Invariant

| Category | Test | Input | Expected |
|---|---|---|---|
| Roundtrip | `test_roundtrip_encode_then_decode_restores_original_payload` | `11 00 22 00 33 44` | decode(encode(x)) == x |
