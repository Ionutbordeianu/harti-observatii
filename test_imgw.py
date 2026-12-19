import unittest

import numpy as np

import imgw


class ImgProducts(unittest.TestCase):
    def test_accumulation_only_from_run_start(self):
        self.assertTrue(imgw.accumulation_span('0-6'))
        self.assertFalse(imgw.accumulation_span('3-6'))
        self.assertFalse(imgw.accumulation_span('6'))

    def test_surface_series_field_mapping(self):
        self.assertEqual(imgw.surface_series_key(11, 'heightAboveGround', 2), 'temperature_2m')
        self.assertEqual(imgw.surface_series_key(33, 'heightAboveGround', 10), 'wind_u_10m')
        self.assertIsNone(imgw.surface_series_key(11, 'isobaricInhPa', 850))

    def test_combine_components_and_preserve_missing_cells(self):
        unit, span, level_type, level = 'kg m**-2', '0-6', 'surface', 0
        components = {'precipitation_accumulation': {
            62: (np.array([2., -3., 10., 5.]), np.array([True, True, True, False]),
                 unit, span, level_type, level),
            63: (np.array([3., 1., 20., 7.]), np.array([True, True, False, True]),
                 unit, span, level_type, level),
        }}

        result = imgw.combine_components('precipitation_accumulation', components)

        self.assertIsNotNone(result)
        values, valid, *metadata = result
        np.testing.assert_array_equal(values[valid], [5., 0.])
        np.testing.assert_array_equal(valid, [True, True, False, False])
        self.assertEqual(metadata, [unit, span, level_type, level])

    def test_arome_total_precipitation_from_code_150(self):
        values = np.array([[0.0, 1.5], [2.0, -0.1]])
        valid = np.array([[True, True], [False, True]])
        components = {'precipitation_accumulation': {150: (values, valid, 'unknown', '0-6', 'surface', 0)}}
        result = imgw.combine_components('precipitation_accumulation', components)
        np.testing.assert_allclose(result[0], [[0.0, 1.5], [2.0, 0.0]])
        np.testing.assert_array_equal(result[1], valid)
        self.assertEqual(result[2], 'kg m**-2')

    def test_missing_component_is_not_summed(self):
        components = {'snowfall_accumulation': {
            78: (np.array([1.]), np.array([True]), 'kg m**-2', '0-6', 'surface', 0),
        }}
        self.assertIsNone(imgw.combine_components('snowfall_accumulation', components))

    def test_incompatible_components_fail_explicitly(self):
        components = {'precipitation_accumulation': {
            62: (np.array([1.]), np.array([True]), 'kg m**-2', '0-6', 'surface', 0),
            63: (np.array([2.]), np.array([True]), 'kg m**-2', '3-6', 'surface', 0),
        }}
        with self.assertRaises(ValueError):
            imgw.combine_components('precipitation_accumulation', components)


if __name__ == '__main__':
    unittest.main()
