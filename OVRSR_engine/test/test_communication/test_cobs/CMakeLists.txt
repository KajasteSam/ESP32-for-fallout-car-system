idf_component_register(
    SRCS
        "test_main.c"
        "test_cobs_decode.c"
        "test_cobs_encode.c"
        "test_cobs_roundtrip.c"
    REQUIRES communication
    PRIV_INCLUDE_DIRS "../../components/communication"
)