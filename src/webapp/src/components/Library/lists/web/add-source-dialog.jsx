import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  Alert,
  Box,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  Stack,
  TextField,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from '@mui/material';

import { getWebSuggestions } from '../../../../utils/web-api';

const isValidUrl = (value) => /^https?:\/\/\S+$/i.test(value.trim());

const AddWebSourceDialog = ({
  onAdd,
  onClose,
  open,
}) => {
  const { t } = useTranslation();
  const [error, setError] = useState('');
  const [isAdding, setIsAdding] = useState(false);
  const [kind, setKind] = useState('');
  const [name, setName] = useState('');
  const [suggestions, setSuggestions] = useState([]);
  const [url, setUrl] = useState('');

  useEffect(() => {
    if (!open) {
      setError('');
      setIsAdding(false);
      setKind('');
      setName('');
      setUrl('');
      return undefined;
    }
    let isCurrent = true;
    getWebSuggestions()
      .then((result) => isCurrent && setSuggestions(result || []))
      .catch(() => {});
    return () => {
      isCurrent = false;
    };
  }, [open]);

  const close = () => {
    if (!isAdding) onClose();
  };

  const add = async (event) => {
    event.preventDefault();
    if (!isValidUrl(url)) return;
    setError('');
    setIsAdding(true);
    try {
      await onAdd({ url: url.trim(), kind, name: name.trim() });
    }
    catch (requestError) {
      setError(requestError.message);
      setIsAdding(false);
    }
  };

  return (
    <Dialog fullWidth maxWidth="sm" onClose={close} open={open}>
      <Box component="form" onSubmit={add}>
        <DialogTitle>{t('library.web.manager.add-dialog.title')}</DialogTitle>
        <DialogContent>
          {error &&
            <Alert severity="error" sx={{ marginBottom: 2 }}>
              {error}
            </Alert>
          }
          {suggestions.length > 0 &&
            <Stack
              alignItems="center"
              direction="row"
              flexWrap="wrap"
              gap={1}
              sx={{ marginBottom: 2, marginTop: 1 }}
            >
              <Typography variant="body2">
                {t('library.web.manager.add-dialog.suggestions')}:
              </Typography>
              {suggestions.map((suggestion) => (
                <Chip
                  clickable
                  disabled={isAdding}
                  key={suggestion.url}
                  label={suggestion.name}
                  onClick={() => {
                    setUrl(suggestion.url);
                    setName(suggestion.name);
                    setKind(suggestion.kind);
                  }}
                  sx={{ minHeight: 36 }}
                />
              ))}
            </Stack>
          }
          <TextField
            autoFocus
            disabled={isAdding}
            error={url.trim() !== '' && !isValidUrl(url)}
            fullWidth
            helperText={t('library.web.manager.add-dialog.url-hint')}
            label={t('library.web.manager.add-dialog.url')}
            margin="dense"
            onChange={(event) => setUrl(event.target.value)}
            value={url}
          />
          <ToggleButtonGroup
            aria-label={t('library.web.manager.add-dialog.kind')}
            color="primary"
            disabled={isAdding}
            exclusive
            fullWidth
            onChange={(_, value) => setKind(value ?? '')}
            sx={{ marginBottom: 1, marginTop: 1 }}
            value={kind}
          >
            <ToggleButton sx={{ minHeight: 44 }} value="">
              {t('library.web.manager.add-dialog.auto')}
            </ToggleButton>
            <ToggleButton sx={{ minHeight: 44 }} value="podcast">
              {t('library.web.manager.add-dialog.podcast')}
            </ToggleButton>
            <ToggleButton sx={{ minHeight: 44 }} value="stream">
              {t('library.web.manager.add-dialog.stream')}
            </ToggleButton>
          </ToggleButtonGroup>
          <TextField
            disabled={isAdding}
            fullWidth
            label={t('library.web.manager.add-dialog.name')}
            margin="dense"
            onChange={(event) => setName(event.target.value)}
            slotProps={{ htmlInput: { maxLength: 100 } }}
            value={name}
          />
        </DialogContent>
        <DialogActions>
          <Button disabled={isAdding} onClick={close} sx={{ minHeight: 44 }}>
            {t('general.buttons.cancel')}
          </Button>
          <Button
            disabled={isAdding || !isValidUrl(url)}
            sx={{ minHeight: 44 }}
            type="submit"
            variant="contained"
          >
            {t('library.web.manager.add-dialog.confirm')}
          </Button>
        </DialogActions>
      </Box>
    </Dialog>
  );
};

export default AddWebSourceDialog;
