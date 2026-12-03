idf_component_register(
    SRCS
        "test_main.c"
        "test_data_frame.c"
    REQUIRES communication
    PRIV_INCLUDE_DIRS "../../components/communication"
)