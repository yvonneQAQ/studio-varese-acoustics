"""Known curve boundaries and transient rejection for provisional phone estimates."""
import unittest
import copy
import numpy as np

from phone_alignment import (NC15, NC20, nc_target_estimate, stable_plateau,
                             calibration_matches_reference, estimate_session)


class PhoneAlignmentTests(unittest.TestCase):
    def test_nc15_boundary_is_not_extrapolated_below_the_curve_family(self):
        self.assertEqual(nc_target_estimate(NC15)['curve_upper_bound'],15)
        self.assertEqual(nc_target_estimate(NC15-5)['curve_upper_bound'],15)
        self.assertIsNone(nc_target_estimate(NC15)['meets_target_verified'])

    def test_nc20_and_an_eight_kilohertz_limited_intermediate_case(self):
        self.assertAlmostEqual(nc_target_estimate(NC20)['interpolated_nc'],20)
        levels=NC15-5;levels[-1]=14
        result=nc_target_estimate(levels)
        self.assertAlmostEqual(result['interpolated_nc'],18)
        self.assertEqual(result['limiting_band_hz'],8000)

    def test_plateau_excludes_initial_settling_and_later_level_changes(self):
        values=[-80,-60,-50,-49]+[-47.1]*8+[-42,-52,-48]
        tone={'level_samples':[{'elapsed_seconds':float(i),'rmsLevelAWeighted':{'value':v}}
                               for i,v in enumerate(values)]}
        result=stable_plateau(tone)
        self.assertEqual(result['start_seconds'],4)
        self.assertEqual(result['end_seconds'],11)
        self.assertAlmostEqual(result['a_weighted_dbfs'],-47.1)
        self.assertAlmostEqual(result['spread_db'],0)

    def test_applied_phone_reference_converts_digital_spectra_once(self):
        cal={'calDataAllInputs':{'calFilePath':'','dBFSAt94dBSPL':-23.,'fullScaleSineVrms':1.},
             'separateCalFileForEachInput':False,'currentInputSelection':'Yamaha DM3 No name 1'}
        snap={'/audio/input-cal':cal,'/audio/java/input-device':{'device':'Yamaha DM3'},
              '/audio/java/input-channel':{'channel':9},'/audio/samplerate':{'value':48000,'unit':'Hz'}}
        ref={'tone_input_snapshot':snap,'dBFSAt94dBSPL':-17.3,'spl_minus_dbfs_offset_db':111.3}
        stage={'complete':True,'snapshot':copy.deepcopy(snap),
               'noise':{'frequency_hz':[31.5,63,125,250,500,1000,2000,4000,8000,16000],
                        'dbfs':[-100.]*10,'duration_seconds':60}}
        session={'created':'test','stages':{'before':stage}}
        before=estimate_session(session,ref)
        stage['snapshot']['/audio/input-cal']['calDataAllInputs']['dBFSAt94dBSPL']=-17.3
        after=estimate_session(session,ref)
        np.testing.assert_allclose(after['estimated_octave_spl_db'],np.full(8,11.3))
        self.assertEqual(before['estimated_octave_spl_db'],after['estimated_octave_spl_db'])
        wrong=copy.deepcopy(stage['snapshot']['/audio/input-cal'])
        wrong['calDataAllInputs']['calFilePath']='a_different_response.txt'
        self.assertFalse(calibration_matches_reference(wrong,ref))
        wrong=copy.deepcopy(stage['snapshot']['/audio/input-cal'])
        wrong['calDataAllInputs']['dBFSAt94dBSPL']=-16.
        self.assertFalse(calibration_matches_reference(wrong,ref))


if __name__=='__main__': unittest.main()
