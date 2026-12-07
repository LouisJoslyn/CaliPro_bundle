% The ODEs for a simple predator/prey model with 2 equations and 4 parameters.
% This model is from page 6, section 3.1 of "A Methodology For Performing
% Global Uncertainty And Sensitivity Analysis In Systems Biology", Marino, et.
% al., Journal of Theoretical Biology, 2008-09-07, doi:
% 10.1016/j.jtbi.2008.04.011.

% From the above cited paper, with y(1) = Q and y(2) = P.

% It has two state variables (Q, P) and several parameters. Q represents the
% density of prey, P represents the density of predators, alpha is the intrinsic
% rate of prey population increase, beta is the predation rate coefficient, sigma is
% the predator mortality rate, and delta is the reproduction rate of predators per
% prey consumed.

% This file can be used as a template for creating a new ODE model. To do so
% copy this file and edit it, replacing the predator/prey parameters and
% equations with those for the new model.
%
% When creating a new model, you will also need to copy and edit file
% lhs_ode_predator_prey_settings_new.m to create a settings file for the new
% model, to define the model parameters values, initial conditions, etc.

function dy = lhs_ode_predator_prey_ode_c(t, y, params)

neq = size(y,1);
dy = zeros(neq,1);

alpha = params(1);
beta = params(2);
sigma = params(3);
delta = params(4);

dy(1) =  alpha*y(1) -  beta*y(1)*y(2);
dy(2) = -sigma*y(2) + delta*y(1)*y(2);

end
