"""The list pages of the quickplot web site (radiation, moist, clouds, surface, ...): a list of titles, each a link
to a plot when the plot exists and grey when it does not.

An entry is (title, pattern) or (title, pattern, zonal pattern).  Patterns are file names without '.<SEASON>.gif';
{v} is the verification chosen in the 'verification' menu, {p} and {t} the precipitation and precipitable-water
observations of the moist page.  A section is a list of entries, a plain string is a heading.
"""

TOA = [
    ('Outgoing Longwave Radiation (All-Sky)', 'olr_{v}'),
    ('Outgoing Longwave Radiation (Clear-Sky)', 'olrc_{v}'),
    ('TOA Longwave Radiation Cloud Forcing', 'olrcf_{v}'),
    ('Outgoing Longwave Radiation (Clear-Sky, Cloud-Cleared 5%)', 'olrc_cc5_{v}'),
    ('TOA Longwave Radiation Cloud Forcing (Cloud-Cleared 5%)', 'olrcf_cc5_{v}'),
    None,
    ('Net TOA Shortwave Radiation (All-Sky)', 'osr_{v}'),
    ('Net TOA Shortwave Radiation (Clear-Sky)', 'osrc_{v}'),
    ('Net TOA Shortwave Radiation Cloud Forcing', 'osrcf_{v}'),
    None,
    ('Incoming Shortwave Radiation', 'radswt_{v}'),
    None,
    ('NET TOA Radiation All Sky', 'nettoa_{v}'),
    ('NET TOA Radiation Clear Sky', 'nettoac_{v}'),
    ('NET TOA Radiation Cloud Forcing', 'toacf_{v}'),
    ('NET TOA Radiation Clear Sky (Cloud-Cleared 5%)', 'nettoac_cc5_{v}'),
    ('NET TOA Radiation Cloud Forcing (Cloud-Cleared 5%)', 'toacf_cc5_{v}'),
    None,
    ('IR Brightness Temperature vs MERGIR', 'tb_MERGIR'),
]

SURF_RAD = [
    'Surface LW',
    ('Upward Longwave Radiation at Surface (All-Sky)', 'lwgup_{v}'),
    ('Upward Longwave Radiation at Surface (Clear-Sky)', 'lwgupc_{v}'),
    ('Upward Longwave Radiation at Surface (Cloud Forcing)', 'lwgupcf_{v}'),
    ('Upward Longwave Radiation at Surface (Clear-Sky, Cloud-Cleared 5%)', 'lwgupc_cc5_{v}'),
    ('Upward Longwave Radiation at Surface (Cloud Forcing, Cloud-Cleared 5%)', 'lwgupcf_cc5_{v}'),
    None,
    ('Downward Longwave Radiation at Surface (All-Sky)', 'lwgdwn_{v}'),
    ('Downward Longwave Radiation at Surface (Clear-Sky)', 'lwgdwnc_{v}'),
    ('Downward Longwave Radiation at Surface (Cloud Forcing)', 'lwgdwncf_{v}'),
    ('Downward Longwave Radiation at Surface (Clear-Sky, Cloud-Cleared 5%)', 'lwgdwnc_cc5_{v}'),
    ('Downward Longwave Radiation at Surface (Cloud Forcing, Cloud-Cleared 5%)', 'lwgdwncf_cc5_{v}'),
    None,
    ('Net Longwave Radiation at Surface (All-Sky)', 'lwgnet_{v}'),
    ('Net Longwave Radiation at Surface (Clear-Sky)', 'lwgnetc_{v}'),
    ('Net Longwave Radiation at Surface (Cloud Forcing)', 'lwgnetcf_{v}'),
    ('Net Longwave Radiation at Surface (Clear-Sky, Cloud-Cleared 5%)', 'lwgnetc_cc5_{v}'),
    ('Net Longwave Radiation at Surface (Cloud Forcing, Cloud-Cleared 5%)', 'lwgnetcf_cc5_{v}'),
    'Surface Net',
    ('Net Radiation at Surface (All-Sky)', 'radnetg_{v}'),
    ('Net Radiation at Surface (Clear-Sky)', 'radnetgc_{v}'),
    None,
    'Surface SW',
    ('Upward Shortwave Radiation at Surface (All-Sky)', 'swgup_{v}'),
    ('Upward Shortwave Radiation at Surface (Clear-Sky)', 'swgupc_{v}'),
    ('Upward Shortwave Radiation at Surface (Cloud Forcing)', 'swgupcf_{v}'),
    None,
    ('Downward Shortwave Radiation at Surface (All-Sky)', 'swgdwn_{v}'),
    ('Downward Shortwave Radiation at Surface (Clear-Sky)', 'swgdwnc_{v}'),
    ('Downward Shortwave Radiation at Surface (Cloud Forcing)', 'swgdwncf_{v}'),
    None,
    ('Net Shortwave Radiation at Surface (All-Sky)', 'swgnet_{v}'),
    ('Net Shortwave Radiation at Surface (Clear-Sky)', 'swgnetc_{v}'),
    ('Net Shortwave Radiation at Surface (Cloud Forcing)', 'swgnetcf_{v}'),
]

MOIST = [
    ('Total Precipitation vs {p}', 'precip_{p}'),
    ('Convective Precipitation vs {p}', 'precipcn_{p}'),
    ('Large-Scale Precipitation vs {p}', 'precipls_{p}'),
    ('Total Precipitation (Land) vs {p}', 'precip_LAND_{p}'),
    ('Convective vs Large-Scale Precipitation', 'precip2'),
    None,
    ('Diurnal Precipitation Amplitude vs IMERG', 'diurnal_amp_IMERG'),
    ('Diurnal Precipitation Phase vs IMERG', 'diurnal_phase_IMERG'),
    None,
    ('Surface Evaporation vs {p}', 'evap_{p}'),
    ('Evap-Precip vs COADS', 'emp_COADS'),
    None,
    ('Analysis Moisture Increment (VINT) vs {p}', 'vint_{p}'),
    ('Analysis Surface Pressure Increment vs {p}', 'psinc_{p}'),
    None,
    ('Total Precipitable Water vs {t}', 'tpw_{t}'),
    None,
    ('Liquid Water Path (Total Cloud Liquid) vs {t}', 'lwp_{t}'),
    ('Total Rain vs {t}', 'tqr_{t}'),
    ('Total Liquid (Cloud + Rain) vs {t}', 'tlwp_{t}'),
    None,
    ('Total Cloud Ice vs {t}', 'tqi_{t}'),
    ('Total Snow vs {t}', 'tqs_{t}'),
    ('Total Graupel vs {t}', 'tqg_{t}'),
]

CLOUDS = [
    '2-D Cloud Fraction vs Verification',
    ('Total 2-D Cloud Fraction vs {v}', 'cldtt_{v}'),
    None,
    ('Low -Level Cloud Fraction vs {v}', 'cldlo_{v}'),
    ('Mid -Level Cloud Fraction vs {v}', 'cldmd_{v}'),
    ('High-Level Cloud Fraction vs {v}', 'cldhi_{v}'),
    None,
    'Cloud Model Diagnostics',
    ('Zonal Mean Cloud Fraction', 'hdiag_FCLD.MOIST_z'),
    None,
    ('Total 2-D Optical Thickness', 'hdiag_TAUTT.SOLAR_0', 'hdiag_TAUTT.SOLAR_z'),
    ('Low-Level Optical Thickness', 'hdiag_TAULO.SOLAR_0', 'hdiag_TAULO.SOLAR_z'),
    ('Mid-Level Optical Thickness', 'hdiag_TAUMD.SOLAR_0', 'hdiag_TAUMD.SOLAR_z'),
    ('High-Level Optical Thickness', 'hdiag_TAUHI.SOLAR_0', 'hdiag_TAUHI.SOLAR_z'),
    None,
    ('Cloud Top Temperature', 'hdiag_CLDTMP.SOLAR_0', 'hdiag_CLDTMP.SOLAR_z'),
    ('Cloud Top Pressure', 'hdiag_CLDPRS.SOLAR_0', 'hdiag_CLDPRS.SOLAR_z'),
]

SURF = [
    ('Skin Temperature', 'hdiag_TS.SURFACE_0', 'hdiag_TS.SURFACE_z'),
    ('Skin Temperature (Land)', 'tskin_{v}'),
    ('Skin Temperature (Ocean)', 'sst_{v}'),
    ('Net Surface Heat Flux vs WHOI', 'NETHEATG_OAfluxes'),
    ('Sensible Heat Flux (Land)', 'hflux_LAND_{v}'),
    ('Sensible Heat Flux (Ocean)', 'hflux_{v}'),
    ('Latent Heat Flux (Land)', 'eflux_LAND_{v}'),
    ('Latent Heat Flux (Ocean)', 'eflux_{v}'),
    ('Taux (Eastward Surface Stress)', 'taux_{v}'),
    ('Tauy (Northward Surface Stress)', 'tauy_{v}'),
    ('Surface Albedo', 'hdiag_ALBEDO.SOLAR_0', 'hdiag_ALBEDO.SOLAR_z'),
    ('Evap-Precip vs COADS', 'emp_COADS'),
    None,
    ('2-meter Temperature', 'T2M_{v}'),
    ('Total 2-D Cloud Fraction', 'hdiag_CLDTT.SOLAR_0', 'hdiag_CLDTT.SOLAR_z'),
    ('Surface Wind', 'SPEED_{v}'),
    ('Surface Wind (Land)', 'SPEED_land_{v}'),
    ('Surface Wind (Ocean)', 'SPEED_ocean_{v}'),
    ('10-meter Wind Speed', 'UU10M_{v}'),
    ('10-meter Wind Speed (Land)', 'UU10M_land_{v}'),
    ('10-meter Wind Speed (Ocean)', 'UU10M_ocean_{v}'),
]

# verification menus: (value, text); the options of a page are the ones for which a plot of the page exists
VERIF = [('cc5_CERES_EBAF-4', 'CERES_EBAF-4 (5% Cld-Clr)'), ('CERES_EBAF-4', 'CERES_EBAF-4'), ('CERES_EBAF', 'CERES_EBAF'),
         ('ERBE', 'ERBE'), ('SRB', 'SRB'), ('ISCCP', 'ISCCP'), ('COADS', 'COADS'), ('GSSTF', 'GSSTF'), ('GPCP', 'GPCP'),
         ('CMAP', 'CMAP'), ('IMERG', 'IMERG'), ('MAC-LWP', 'MAC-LWP'), ('merra', 'MERRA-1 Reanalysis'),
         ('MERRA-2', 'MERRA-2 Reanalysis'), ('ERA5', 'ERA5    Reanalysis'), ('ecinterim', 'ERA-Interim')]
PRECIP_OBS = ['GPCP', 'CMAP', 'IMERG', 'ecinterim', 'MERRA-2', 'ERA5']
TPW_OBS = ['SRB', 'ssmi', 'GSSTF', 'MAC-LWP', 'MERRA-2', 'ERA5']

try:
    from .pagespec import SPEC as _SPEC
except Exception:                                    # pragma: no cover
    _SPEC = {}


def _from_spec(name, links=()):
    s = _SPEC[name]
    sec = [(e[0], e[1] or '', e[2]) if e[2] else (e[0], e[1] or '') for e in s['entries']]
    return dict(title=s['title'], sels=[], sections=sec, links=list(links))


LIST_PAGES = {
    'radiation': dict(title='Radiation', special='radiation'),
    'rad_toa': dict(title='TOA Radiative Fluxes', sels=['v'], sections=TOA, up='radiation', v_options=[v for v, _ in VERIF if not v.startswith('cc5_')]),
    'rad_surf': dict(title='Surface Radiative Fluxes', sels=['v'], sections=SURF_RAD, up='radiation', v_options=[v for v, _ in VERIF if not v.startswith('cc5_')]),
    'moist': dict(title='Moist Processes', sels=['p', 't'], sections=MOIST),
    'clouds': dict(title='Clouds', sels=['v'], sections=CLOUDS, v_options=['SRB', 'ISCCP', 'COADS', 'merra', 'MERRA-2', 'ERA5']),
    'moist_conv': _from_spec('moist_conv') if 'moist_conv' in _SPEC else None,
    'gwd': _from_spec('gwd', [('Horizontal Matrix', 'gwd_matrix')]) if 'gwd' in _SPEC else None,
    'surf': dict(title='Surface/2-D', sels=['v'], sections=SURF, v_options=['COADS', 'GSSTF', 'merra', 'MERRA-2', 'ERA5']),
}

# the surface page: the entries of the web page; the ones that the page shows grey get the name of the plot that would belong to them
_HAND = {t: p for t, *r in [(e[0], e[1]) for e in SURF if isinstance(e, tuple)] for p in [r[0]]}
_HAND.update({'Surface Eastward Wind (Land)': 'US_land_{v}', 'Surface Northward Wind (Land)': 'VS_land_{v}',
              'Surface Eastward Wind (Ocean)': 'US_ocean_{v}', 'Surface Northward Wind (Ocean)': 'VS_ocean_{v}',
              '10-meter Eastward Wind (Land)': 'U10M_land_{v}', '10-meter Northward Wind (Land)': 'V10M_land_{v}',
              '10-meter Eastward Wind (Ocean)': 'U10M_ocean_{v}', '10-meter Northward Wind (Ocean)': 'V10M_ocean_{v}'})
if 'surf' in _SPEC:
    _sec = []
    for lab, main, zon in _SPEC['surf']['entries']:
        if not lab or lab.startswith('Home'):
            continue
        if main:
            _sec.append((lab, main, zon) if zon else (lab, main))
        else:
            _sec.append((lab, _HAND.get(lab, '')))
    LIST_PAGES['surf']['sections'] = _sec
LIST_PAGES['tseries'] = dict(title='Time Series', sels=[], yearlevel=True, sections=[
    ('Surface Pressure', 'PS_TIME_SERIES'), ('Kinetic Energy', 'KE_TIME_SERIES'), ('TOA Radiation (Total)', 'RAD_TIME_SERIES'),
    ('TOA Radiation (Clim)', 'RAD_TIME_SERIES_CLIM'), ('Aerosols', 'AEROSOL_TIME_SERIES'),
    ('Precip & Evap (Comparison)', 'PME_TIME_SERIES.GPCP'), ('Total Precipitable Water (Comparison)', 'TPW_TIME_SERIES.ssmi'),
    ('TOA Radiation (Total) (Comparison)', 'RAD_TIME_SERIES.CERES_EBAF'), ('TOA Radiation (Clim) (Comparison)', 'RAD_TIME_SERIES_CLIM.CERES_EBAF')])
LIST_PAGES['zonal'] = dict(title='Zonal Mean Prognostics', sels=[], sections=[
    'Zonal Mean Vertical Cross-Sections',
    ('Zonal U-Wind (1000-0.02 mb)', 'zonal_MERRA-2_uwnd'), ('Meridional V-Wind (1000-0.02 mb)', 'zonal_MERRA-2_vwnd'),
    ('Temperature (1000-0.02 mb)', 'zonal_MERRA-2_tmpu'), ('Relative Humidity (1000-5 mb)', 'zonal_MERRA-2_rh'),
    ('Meridional Streamfunction', ''), ('Residual Circulation', ''), None,
    ('Quasi-Biennial Oscillation', 'QBO_MERRA-2'), ('Antarctic Vortex Breakup', ''),
    ('Meridional Streamfunction & Residual Circulation', ''), ('Stratospheric & Mesospheric Water Vapor', 'zonal.log_qv'),
    'Stratospheric Transport Diagnostics',
    ('WSTAR Turn Around Lats (TALATS)', 'WSTAR_Turn_Around_Lats', 'WSTAR_B_Turn_Around_Lats', '(*)'),
    ('WSTAR_using_Averaged_TALATS', 'WSTAR_using_Averaged_TALATS', 'WSTAR_B_using_Averaged_TALATS', '(*)'),
    ('WSTAR_using_Individual_TALATS', 'WSTAR_using_Individual_TALATS', 'WSTAR_B_using_Individual_TALATS', '(*)'),
    ('WSTAR_using_Level-Dependent_TALATS', 'WSTAR_using_Level-Dependent_TALATS', 'WSTAR_B_using_Level-Dependent_TALATS', '(*)'), None,
    ('WSTAR Profile using Averaged TALATS (vs CMPID)', ''), ('WSTAR Profile using Individual TALATS (vs CMPID)', ''),
    ('WSTAR Profile using Level-Dependent TALATS (vs CMPID)', ''), None,
    ('Eliassen-Palm Flux Divergence: {expid}', 'EP_Flux_{expid}'), ('Eliassen-Palm Flux Divergence: MERRA-2', 'EP_Flux_MERRA-2'),
    'Zonal Mean Vertical Profiles',
    ('Zonal Mean U-Wind', 'line_U_z'), ('Zonal Mean V-Wind', 'line_V_z'), ('Zonal Mean Temperature', 'line_T_z'),
    ('Zonal Mean Specific Humidity', 'line_Q_z'), ('Zonal Mean Relative Humidity', 'line_RH2_z'),
    'Zonal Mean Latitudinal Profiles',
    ('U-Wind (200-mb & 850-mb)', 'line_U_lats'), ('V-Wind (200-mb & 850-mb)', 'line_V_lats'), ('Temperature (100-mb & 850-mb)', 'line_T_lats'),
    ('Specific Humidity (500-mb & 925-mb)', 'line_Q_lats'), ('Relative Humidity (500-mb & 925-mb)', 'line_RH2_lats'),
    ('Heights (300-mb & 850-mb)', 'line_ZLE_lats'), ('Sea-Level Pressure', 'line_SLP_lats')])
LIST_PAGES = {k: v for k, v in LIST_PAGES.items() if v}
LIST_PAGES['moist']['links'] = [('Horizontal Matrix', 'moist_matrix'), ('Horizontal Tendencies Matrix (by source)', 'moist_tend_matrix'),
                                ('Horizontal Tendencies Matrix (by species)', 'moist_tend_species_matrix'),
                                ('Convective Mass Flux Diagnostics (3D)', 'moist_conv_matrix'),
                                ('Convective Mass Flux Diagnostics (2D)', 'moist_conv')]
