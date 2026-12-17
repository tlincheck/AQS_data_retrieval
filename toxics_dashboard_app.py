#%%
from dash import Dash, dcc, html, callback, Output, Input, dash_table
import plotly.express as px
import plotly.graph_objects as go
import dash_bootstrap_components as dbc
import pandas as pd
import numpy as np
from scipy import stats 
from scipy.stats import t as t_dist

# Incorporate the data
df = pd.read_csv('merged_data_processed.csv')
df['Date'] = pd.to_datetime(df['Date'])


### CALCULATE QUARTERLY STATISTICS ###
# For each year/pollutant/site, calculate the quarterly mean and max values 

# Create a new column for quarter   
df['Quarter'] = pd.to_datetime(df['Date']).dt.to_period('Q')

# Create a new column for quarter number (1-4)
df['Quarter_Number'] = pd.to_datetime(df['Date']).dt.quarter

# Create a new column for year
df['Year'] = pd.to_datetime(df['Date']).dt.year

# Group by year, quarter, pollutant, and site, then calculate mean, max, and count
quarterly_stats = df.groupby(['Year', 'Quarter_Number', 'Parameter', 'Site ID']).agg(
    Sample_Average=('Sample Value', 'mean'),
    Sample_Max=('Sample Value', 'max'),
    Sample_Count=('Sample Value', 'count'),
    Sample_Std=('Sample Value', 'std'), # sample standard deviation (SEM)
    Sample_sem=('Sample Value', 'sem') # standard error of the mean
).reset_index() 

# Confidence Interval (CI) Calculation:
# CI = sample mean ± (t-value * SEM))
# SEM = sample standard deviation / sqrt(sample size)

# Calculate the t-value for 95% confidence interval based on sample size
t_value = stats.t.ppf(0.975, df=quarterly_stats['Sample_Count'] - 1)  # two-tailed # 0.975 corresponds to (1 - alpha/2)

# Calculate the margin of error for the confidence interval
margin_of_error = t_value * (quarterly_stats['Sample_Std'] / np.sqrt(quarterly_stats['Sample_Count']))

# Calculate confidence intervals for each site and quarter
# quarterly_stats['Sample_CI_Lower'] = quarterly_stats['Sample_Average'] - 1.96 * (quarterly_stats['Sample_Std'] / np.sqrt(quarterly_stats['Sample_Count']))
quarterly_stats['Sample_CI_Lower'] = quarterly_stats['Sample_Average'] - margin_of_error
quarterly_stats['Sample_CI_Upper'] = quarterly_stats['Sample_Average'] + margin_of_error

# Remove commas from MAAC columns for casting to float() 
df['MAAC ppb'] = df['MAAC ppb'].str.replace(',', '', regex=False)
df['MAAC ug/m3'] = df['MAAC ug/m3'].str.replace(',', '', regex=False)

#%%

#%%
### CALCULATE ANNUAL STATISTICS ###
annual_stats = df.groupby(['Year', 'Parameter', 'Site ID']).agg(
    Sample_Average=('Sample Value', 'mean'),
    Sample_Max=('Sample Value', 'max'),
    Sample_Count=('Sample Value', 'count'),
    Sample_Std=('Sample Value', 'std'), # sample standard deviation
    Sample_sem=('Sample Value', 'sem') # standard error of the mean
).reset_index()

# Calculate the student t-value for 95% confidence interval based on sample size
t_value_annual = stats.t.ppf(0.975, df=annual_stats['Sample_Count'] - 1)  # two-tailed # 0.975 corresponds to (1 - alpha/2)

# Calculate the margin of error for the confidence interval
margin_of_error_annual = t_value_annual * (annual_stats['Sample_Std'] / np.sqrt(annual_stats['Sample_Count']))

# Calculate confidence intervals for each site and year
annual_stats['Sample_CI_Lower'] = annual_stats['Sample_Average'] - margin_of_error_annual
annual_stats['Sample_CI_Upper'] = annual_stats['Sample_Average'] + margin_of_error_annual

#%% # Function to calculate 95% CI for quarterly data

# # Option 2: More efficient approach (AI generated)
def calculate_group_ci(group):
    """Calculate CI for grouped data"""
    values = group['Sample Value'].dropna()
    n = len(values)
    
    if n < 2: # If less than 2 samples
        return pd.Series({
            'Mean': np.nan,
            'Std': np.nan,
            'CI_Lower_95': np.nan,
            'CI_Upper_95': np.nan,
            'Count': n,
        })
    
    mean = values.mean()
    std = values.std(ddof=1)
    
    # scipy.stats.t.interval returns (lower, upper)
    ci_lower, ci_upper = t_dist.interval(
        confidence=0.95,
        df=n-1,
        loc=mean,
        scale=std/np.sqrt(n)
    )
    
    return pd.Series({
        'CI_Lower_95': ci_lower,
        'CI_Upper_95': ci_upper,
        'Mean': mean,
        'Std': std,
        'Count': n,
    })

# Apply to each group
ci_stats = df.groupby(['Year', 'Quarter', 'Parameter', 'Site ID']).apply(
    calculate_group_ci).unstack().reset_index()

#%%
# Function to retrieve MAAC values for plotting
def get_MAAC(data): # Input is dataframe for current parameter being plotted on scatterplot
                    # Input: sample_df

    unit = data['Units'].iloc[0] # Retrieve units column in df - save 1st value

    if 'parts per billion' in unit.lower():
        maac_value = float(data['MAAC ppb'].iloc[0])
    elif 'micrograms' in unit.lower():
        maac_value = float(data['MAAC ug/m3'].iloc[0])
    elif 'nanogram' in unit.lower():
        maac_value = float(data['MAAC ug/m3'].iloc[0]) * 1000 # Convert MAAC value to nanograms
    else:
        maac_value = None

    return maac_value, unit


#%%
# Create a dictionary for dropdown options
param_dropdown_opts = [
    {'label': p, 'value': c}
    for c, p in df[['Parameter Code', 'Parameter']].drop_duplicates().values
]


# Create year dropdown options
yr_dropdown_opts = [{'label': str(year), 'value': year} for year in sorted(df['Date'].dt.year.unique())]

# Create color mapping dict
site_colors = dict(zip(df["Site ID"].unique(), px.colors.qualitative.G10))

color_dict = {str(site): str(color) for site, color in zip(df["Site ID"].unique(), px.colors.qualitative.Safe)}

# 1. Sort the list of unique legend entries alphabetically or customly + cast to string
sorted_sites = [str(x) for x in sorted(df["Site ID"].unique())]

# Formatting parameters for dcc.RangeSlider
dateMin = df['Date'].min()
dateMax = df['Date'].max()


# Initial filter
i = 43502 # initial parameter code (set to 'Formaldehyde')
sample_df = (df.loc[df['Parameter Code'] == i].copy()).sort_values('Site ID') # param df for all yrs of data
sample_df["Site ID"] = sample_df["Site ID"].astype('string')
initial_param = sample_df['Parameter'].iloc[0]
initial_year = df['Date'].dt.year.max() # used to define 
initial_unit = sample_df['Units'].iloc[0]

maac, param_unit = get_MAAC(sample_df) # Returns MAAC value and parameter unit

initial_fig = px.scatter(sample_df, x="Date", y="Sample Value", color="Site ID",
                        color_discrete_map=color_dict,
                    #    / category_orders={color_dict: [str(x) for x in sorted(sample_df["Site ID"].unique())]},
                        title=f'{initial_param} - {initial_year}'
                         )

# Define size and style of scatter plot markers
initial_fig.update_traces(marker=dict(size=16,
                              line=dict(width=3,
                                        color='DarkSlateGrey')),
                  selector=dict(mode='markers'))


# Get the min and max dates for the filtered data
max_year = sample_df['Date'].dt.year.max()
initial_dateMin = pd.Timestamp(year=max_year, month=1, day=1) # sample_df['Date'].min()
initial_dateMax = sample_df['Date'].max()

# initial_fig.update_traces(mode="lines+markers")

initial_fig.update_layout(height=600)

initial_fig.update_xaxes(
    range=[initial_dateMin, initial_dateMax],
    autorange=False,
    rangeslider_visible=True,
    type='date'
)

initial_fig.update_yaxes(title_text= f"{initial_unit}")


# Calculate quarterly statistics for bar chart
sample_stats = quarterly_stats.loc[(quarterly_stats['Year']==initial_year) & (quarterly_stats['Parameter']==initial_param)].copy()

# Convert Site ID to string for proper display in the bar chart
sample_stats['Site ID'] = sample_stats['Site ID'].astype('string')

initial_fig_bar = px.bar(
    data_frame=sample_stats,  
    x="Quarter_Number", 
    y="Sample_Average",
    barmode='group',
    color="Site ID",
    color_discrete_map=color_dict,
    labels={'Sample_Average': 'Sample_Average'},
    height=400)
# initial_fig_bar.show()
# fig_bar = initial_fig_bar


# Find annual statistics (mean, max, and count) for initial selected parameter
annual_sample_stats = annual_stats.loc[annual_stats['Parameter'] == initial_param].copy()

# Plot annual mean sample values for the initial selected parameter
initial_fig_yearly_mean = px.line(
    annual_sample_stats,
    x='Year',
    y='Sample_Average',
    color='Site ID',
    color_discrete_map=color_dict,
    markers=True,
    title='Annual Mean Sample Value (by Site)',
    labels={'Year': 'Year', 'Sample_Average': 'Mean Sample Value'},
)

initial_fig_yearly_mean.update_layout(
    title={'x': 0.5, 'xanchor': 'center', 'y': 0.98, 'yanchor': 'top'},
    margin={'t': 40},
)

#%%
# Initialize app with bootstrap theme
app = Dash(__name__, external_stylesheets=[dbc.themes.BOOTSTRAP])


# App layout with two columns
app.layout = dbc.Container([
    # Row 1 - Title
    dbc.Row([
        html.H1('Air Toxics Monitor - Postprocessed Data', className='mb-4 mt-4 text-center') #mb = margin-bottom, mt = margin-top
    ]),

    # Row 2 - Controls and Scatter Plot
    dbc.Row([
    dbc.Col(
        dbc.Card([
            dbc.CardHeader(html.H5("Controls", className="mb-0")),
            dbc.CardBody([
                # First dropdown component - Parameter selection
                html.Label("Select Parameter:", className="fw-bold"),
                dcc.Dropdown(
                    id="param-dropdown",
                    options=param_dropdown_opts,
                    value=i,
                    multi=False,
                    className="mb-3"
                ),
                # Second dropdown component - Year selection
                html.Label("Select Year:", className="fw-bold"),
                dcc.Dropdown(
                    id="year-dropdown",
                    options=yr_dropdown_opts,
                    value=initial_year,
                    multi=False,
                    className="mb-4"
                ),

                dcc.Checklist(
                    id="MAAC-threshold-toggle",
                    options=[{"label": " Show MAAC Threshold Line", "value": "show"}],
                    value=[],
                    className="fw-bold text-success mt-2",
                ),

                html.H6('Scatter Plot Samples', className='mb-2 mt-3'),
                html.Div(
                    id="stats-display",
                    className="p-2 bg-light rounded",
                    style={"flex": "1", "overflowY": "auto"}
                ),
            ])
        ], className="h-100"),
        width=3
    ),

    dbc.Col(
        dbc.Card([
            dbc.CardHeader("Scatter Plot"),
            dbc.CardBody(
                dcc.Graph(
                    id="scatter-plot",
                    figure=initial_fig,
                    style={"height": "600px"}
                ),
                className="p-2"
            )
        ], className="h-100"),
        width=9  # AI change: use the remaining grid width to align this card with the row below.
    ),
    ], className="g-1"),


    dbc.Row([
        # Left Column - Quarterly Average by Site
        dbc.Col(
            dbc.Card([
                dbc.CardHeader('Quarterly Average by Site'),
                dbc.CardBody(
                    dcc.Graph(
                        id='bar-chart',
                        figure=initial_fig_bar,
                        style={'height': '400px'}
                    ),
                    className='p-2'
                )
            ], className='h-100'),
            width=6
        ),

        # Right Column - Annual Mean Plot
        dbc.Col(
            dbc.Card([
                dbc.CardHeader('Annual Mean by Site'),
                dbc.CardBody(
                    dcc.Graph(
                        id='yearly-mean-plot',
                        figure=initial_fig_yearly_mean,
                        style={'height': '400px', 'width': '100%'}
                    ),
                    className='p-2 d-flex justify-content-center align-items-center'
                )
            ], className='h-100'),
            width=6
        ),

    ], className='g-1 mb-4'),

    dbc.Row([
        # Quarterly Statistics and Sample Data
        dbc.Col(
            dbc.Card([
                dbc.CardHeader(html.H5('Quarterly Statistics', className='mb-0')),
                dbc.CardBody([
                    # Show the selected year's quarterly aggregates in place of summary text.
                    dash_table.DataTable(
                        id='quarterly-data-table',
                        columns=[
                            {'name': 'Quarter', 'id': 'Quarter_Number'},
                            {'name': 'Site ID', 'id': 'Site ID'},
                            {'name': 'Mean', 'id': 'Sample_Average'},
                            {'name': 'Max', 'id': 'Sample_Max'},
                            {'name': 'Samples', 'id': 'Sample_Count'},
                            {'name': '95% CI Lower', 'id': 'Sample_CI_Lower'},
                            {'name': '95% CI Upper', 'id': 'Sample_CI_Upper'},
                        ],
                        data=[],
                        page_action='native',
                        page_size=8,
                        sort_action='native',
                        style_table={'overflowX': 'auto'},
                        style_cell={
                            'padding': '0.4rem',
                            'textAlign': 'left',
                            'whiteSpace': 'nowrap',
                        },
                        style_header={
                            'fontWeight': 'bold',
                            'backgroundColor': '#f8f9fa',
                        },
                    ),
                    dash_table.DataTable(
                        id='scatter-data-table',
                        columns=[
                            {'name': 'Date', 'id': 'Date'},
                            {'name': 'Site ID', 'id': 'Site ID'},
                            {'name': 'Sample Value', 'id': 'Sample Value'},
                        ],
                        data=[],
                        page_action='native',
                        page_size=8,
                        sort_action='native',
                        style_table={'overflowX': 'auto'},
                        style_cell={
                            'padding': '0.4rem',
                            'textAlign': 'left',
                            'whiteSpace': 'nowrap',
                        },
                        style_header={
                            'fontWeight': 'bold',
                            'backgroundColor': '#f8f9fa',
                        },
                    ),
                ], style={'minHeight': '400px'})
            ], className='h-100'),
            width=8
        ),
    ], justify='center', className='mb-4'),

], fluid=False)  # AI change: center the dashboard and add consistent outer margins.

@callback(
    Output('scatter-plot', 'figure'), # component-id='scatter-plot' ; # component_property='figure'
    Output('stats-display', 'children'),
    Output('bar-chart', 'figure'),
    # Refresh the quarterly aggregates table with each parameter/year selection.
    Output('quarterly-data-table', 'data'),
    Output('scatter-data-table', 'data'),
    Output('yearly-mean-plot', 'figure'),
    Input('param-dropdown', 'value'),
    Input('year-dropdown', 'value'),
    Input("MAAC-threshold-toggle", "value"),
)
def update_plot(selected_param_code, selected_year, toggle_value):
    # Filter by Parameter Code (which is what the dropdown returns)
    filtered_df = df[(df['Parameter Code'] == selected_param_code) & (df['Date'].dt.year == selected_year)]
    
    # Get the parameter name for display
    param_name = filtered_df['Parameter'].iloc[0] if len(filtered_df) > 0 else 'Unknown'
    param_units = filtered_df['Units'].iloc[0] if len(filtered_df) > 0 else 'Unknown'

    # Get the maac value and unit for the selected parameter
    maac, param_unit = get_MAAC(filtered_df) # Returns MAAC value and parameter unit
    
    filtered_df['Site ID'] = filtered_df['Site ID'].astype(str) # Needed to correctly group the data into separate sites
    
    # TODO Review these AI edits
    table_data = filtered_df[['Date', 'Site ID', 'Sample Value']].copy()
    table_data['Date'] = table_data['Date'].dt.strftime('%Y-%m-%d')
    table_data = table_data.to_dict('records')

    fig = px.scatter(
        data_frame=filtered_df, 
        x="Date", 
        y="Sample Value", 
        color="Site ID",
        color_discrete_map=color_dict,
        title=f'{param_name} - {selected_year}',
        labels={'Sample Value': 'Value'}
    )

    # Set x-axis range to the selected year
    year_start = pd.Timestamp(year=selected_year, month=1, day=1)
    year_end = pd.Timestamp(year=selected_year, month=12, day=31)

    # Add MAAC value to scatter plot
    if maac is not None and 'show' in toggle_value:
        # initial_fig.add_hline(y=maac, xref="paper") # , line_color='green', line_dash='dash', line_width=2#, label=f'MAAC ({param_unit}): {maac:.2f}'
        fig.add_trace(
            go.Scatter(
                x=[year_start, year_end],
                y=[maac, maac],
                mode="lines",
                line=dict(color='green', width=2, dash='dash'),
                name="MAAC",
                showlegend=True,
                hoverinfo="skip",
                xaxis="x",   # Protects against layout drops
                yaxis="y"    # Protects against layout drops
            )
        )
    
    fig.update_xaxes(
    range=[year_start, year_end],
    autorange=False,
    rangeslider_visible=True,
    type='date'
    )

    fig.update_layout(
        title={
            "text": f'24hr Average Samples - {selected_year} {param_name}',
            "font": {"weight": "bold"}, # Sets weight natively
            'x' : 0.5,
            "xanchor": 'center',
            "yref": "paper",
            "yanchor" : "bottom"
            
        },
        # margin=dict(t=180)
    )

    fig.update_yaxes(title_text=f'{param_units}')

    fig.update_traces(marker=dict(size=8,
                      line=dict(width=1,
                      color='DarkSlateGrey')),
                      selector=dict(mode='markers'))

    # Create stats display
    # TODO Update stats to show the specified year values
    stats = html.Div([
        html.P(f"Parameter: {param_name}", className='mb-2'),
        html.P(f"Year: {selected_year}", className='mb-2'),
        html.P(f"Number of Samples: {len(filtered_df)}", className='mb-2'),
        html.P(f"Annual Mean: {filtered_df['Sample Value'].mean():.2f}", className='mb-2'),
        html.P(f"Annual Max: {filtered_df['Sample Value'].max():.2f}", className='mb-2'),
        html.P(f"MAAC: {maac:.2f}", className='mb-0'),
    ])
    
    # Add bar chart update
    bar_stats = quarterly_stats.loc[(quarterly_stats['Year']==selected_year) & 
                                     (quarterly_stats['Parameter']==param_name)].copy()
    bar_stats['Site ID'] = bar_stats['Site ID'].astype(str) # Needed to correctly group the data into separate sites
    


    fig_bar = px.bar(
        data_frame=bar_stats,  
        x="Quarter_Number", 
        y="Sample_Average",
        barmode='group',
        color="Site ID",
        color_discrete_map=color_dict,
        # title=f'{param_name} - Quarterly Average by Site',
        labels={'Sample_Average': 'Sample Average', 'Quarter_Number': 'Quarter'},
        height=400
    )

    fig_bar.update_layout(
        title={
            "text": f'{param_name} - Quarterly Average by Site',
            "font": {"weight": "bold"}, # Sets weight natively
            'x' : 0.5,
            "xanchor": 'center',
            "yref": "paper",
            "yanchor" : "bottom"
        },
    )

    annual_sample_stats = annual_stats.loc[
        annual_stats['Parameter'] == param_name
    ].copy()
    annual_sample_stats['Site ID'] = annual_sample_stats['Site ID'].astype(str)
    fig_yearly_mean = px.line(
        annual_sample_stats,
        x='Year',
        y='Sample_Average',
        color='Site ID',
        color_discrete_map=color_dict,
        markers=True,
        title='Annual Mean Sample Value (by Site)',
        labels={'Year': 'Year', 'Sample_Average': 'Mean Sample Value'},
    )
    fig_yearly_mean.update_layout(
        title={'x': 0.5, 'xanchor': 'center', 'y': 0.98, 'yanchor': 'top'},
        margin={'t': 40},
    )

    # Send only the displayed bar_stats fields to the quarterly data table.
    quarterly_table_data = bar_stats[
        [
            'Quarter_Number',
            'Site ID',
            'Sample_Average',
            'Sample_Max',
            'Sample_Count',
            'Sample_CI_Lower',
            'Sample_CI_Upper',
        ]
    ].to_dict('records')

    return fig, stats, fig_bar, quarterly_table_data, table_data, fig_yearly_mean


if __name__ == '__main__':
    app.run(port=8050, debug=True)