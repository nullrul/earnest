from counter import free


# [utest->shop-req-12]
def test_free():
    assert [free(5, 2), free(5, 5), free(5, 6)] == [3, 0, 0]
